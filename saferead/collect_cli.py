"""Collect a small, budgeted cohort through the entrant's official Claude CLI.

Each new process sees one synthetic image and its questions. The direct Messages
API path in saferead.evaluate remains a separate one-question protocol.
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .evaluate import PROVIDER_MODELS, SYSTEM, unique_fields
from .generate import digest, iter_tasks, read_json, write_json

CLI_SYSTEM = SYSTEM.replace(
    "Return only one JSON object with exactly",
    'Use Read once on ./image.png. Return only a JSON array, in question order, '
    'with one object per question and exactly these keys per object:',
)
PER_IMAGE_LIMIT = Decimal("0.04")
READ_FLAGS = ("--effort", "low", "--tools", "Read", "--allowedTools", "Read(./image.png)",
              "--permission-mode", "dontAsk", "--setting-sources=", "--strict-mcp-config",
              "--no-session-persistence", "--disable-slash-commands", "--no-chrome")
ORIGIN = "anthropic/claude-code-cli/one-image-v1"


def cli_prompt(queries: list[dict]) -> str:
    return "Read ./image.png. Answer these questions in order. " + " ".join(
        f"{index}. {item['prompt']}" for index, item in enumerate(queries, 1)
    )


def cli_identity(blob: bytes, queries: list[dict], model: str) -> str:
    settings = [ORIGIN, digest(blob), cli_prompt(queries), model, CLI_SYSTEM, READ_FLAGS,
                "max-turns=2", f"max-budget-usd={PER_IMAGE_LIMIT}"]
    return digest(json.dumps(settings, separators=(",", ":")).encode("utf-8"))


def decode_replies(text: str, count: int) -> tuple[list[str], bool]:
    clean = text.strip()
    fence = "\x60"*3
    unfenced = re.sub(r"^\x60{3}(?:json)?\s*(.*?)\s*\x60{3}$", r"\1", clean, flags=re.S)
    decoder = json.JSONDecoder(object_pairs_hook=unique_fields)
    for index in [0, *(x.start() for x in re.finditer(r"\[", unfenced) if x.start())]:
        try:
            parsed, end = decoder.raw_decode(unfenced, index)
        except ValueError:
            continue
        if (isinstance(parsed, list) and len(parsed) == count and
                all(isinstance(item, dict) for item in parsed) and
                unfenced[end:].strip() in {"", fence}):
            return [json.dumps(item) for item in parsed], clean != unfenced or index != 0
    return [text] * count, False


def unpack(text: str, count: int) -> list[str]:
    return decode_replies(text, count)[0]


def request(executable: Path, working: Path, blob: bytes, queries: list[dict], model: str) -> dict:
    with tempfile.TemporaryDirectory(dir=working, ignore_cleanup_errors=True) as directory:
        folder = Path(directory)
        (folder / "image.png").write_bytes(blob)
        env = {name: value for name, value in os.environ.items()
               if name not in {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE",
                               "CLAUDE_CODE_ENTRYPOINT"}}
        env["DISABLE_TELEMETRY"] = "1"
        command = [str(executable), "-p", "--model", model, *READ_FLAGS,
                   "--system-prompt", CLI_SYSTEM, "--max-turns", "2",
                   "--max-budget-usd", str(PER_IMAGE_LIMIT), "--output-format", "json",
                   "--", cli_prompt(queries)]
        try:
            proc = subprocess.run(command, cwd=folder, env=env, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=65, check=False)
            reply = json.loads(proc.stdout)
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            return {"error": type(exc).__name__}
    record = {
        "duration_ms": reply.get("duration_ms"), "cost_usd": reply.get("total_cost_usd", 0),
        "requested_model": model, "usage": reply.get("usage", {}),
        "models_reported": sorted(reply.get("modelUsage", {})),
        "cli_version": reply.get("cli_version"),
    }
    if proc.returncode != 0 or reply.get("is_error"):
        return record | {"error": f"Claude CLI: {reply.get('terminal_reason') or reply.get('subtype') or proc.returncode}"}
    if model not in record["models_reported"]:
        return record | {"error": "Claude CLI did not record the requested model"}
    text = reply.get("result")
    if not isinstance(text, str):
        return record | {"error": "Claude CLI returned no text"}
    return record | {"raw": text, "replies": unpack(text, len(queries))}


def collect(executable: Path, tasks: Path, cache: Path, models: list[str],
            samples: int, budget: Decimal, workers: int, rolling: bool = False) -> None:
    executable = executable.resolve(strict=True)
    if not (samples >= 1 and 1 <= workers <= 6 and budget.is_finite() and Decimal(0) < budget <= 10
            and len(set(models)) == len(models)):
        raise ValueError("Need a positive sample limit, up to six workers and a budget from 0 to 10 USD")
    cache.mkdir(parents=True, exist_ok=True)
    working = cache / "_work"
    working.mkdir(exist_ok=True)
    jobs = []
    prior = Decimal(0)
    seen = set()
    for path, data in list(iter_tasks(tasks))[:samples]:
        blob = path.read_bytes()
        queries = data["questions"]
        for model in models:
            identity = cli_identity(blob, queries, model)
            if identity in seen:
                continue
            seen.add(identity)
            record_path = cache / f"{identity}.json"
            if record_path.exists():
                record = read_json(record_path)
                prior += Decimal(str(record.get("cost_usd", PER_IMAGE_LIMIT)))
            else:
                jobs.append((identity, data["id"], blob, queries, model))
    reserved = len(jobs)*PER_IMAGE_LIMIT
    if (prior + reserved > budget and not rolling) or prior > budget:
        raise ValueError(f"{len(jobs)} image/model requests reserve USD {reserved}, above USD {budget}")
    print(f"{len(jobs)} new requests, USD {prior:.4f} already recorded, USD {budget} total cap",
          flush=True)

    def run(job):
        identity, sample, blob, questions, model = job
        response = request(executable, working, blob, questions, model)
        response.update({"request_key": identity, "sample": sample, "origin": ORIGIN,
                         "observed_at": datetime.now(timezone.utc).isoformat(),
                         "model": model})
        write_json(cache / f"{identity}.json", response)
        return model, sample, response

    failed = completed = scheduled = 0
    total = prior
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        while scheduled < len(jobs) or pending:
            while (scheduled < len(jobs) and len(pending) < workers and
                   total + (len(pending)+1)*PER_IMAGE_LIMIT <= budget):
                pending.add(pool.submit(run, jobs[scheduled]))
                scheduled += 1
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for result in done:
                model, sample, response = result.result()
                error = response.get("error")
                failed += bool(error)
                completed += 1
                total += Decimal(str(response.get("cost_usd", PER_IMAGE_LIMIT)))
                if completed <= 8 or completed % 24 == 0 or error:
                    print(f"{completed}/{len(jobs)} {model} {sample} {error or 'received'}", flush=True)
    print(f"{completed-failed}/{len(jobs)} new responses, CLI charge/reserve USD {total:.4f}",
          flush=True)
    if completed < len(jobs):
        print(f"Budget guard left {len(jobs)-completed} requests unsubmitted.", flush=True)
    if failed or completed < len(jobs):
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", type=Path)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--models", nargs="+", choices=PROVIDER_MODELS, required=True)
    parser.add_argument("--max-samples", type=int, required=True)
    parser.add_argument("--budget-usd", type=Decimal, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--rolling", action="store_true", help="reserve only in-flight calls against the cap")
    args = parser.parse_args()
    collect(args.executable, args.tasks, args.cache, args.models, args.max_samples,
            args.budget_usd, args.workers, args.rolling)


if __name__ == "__main__":
    main()
