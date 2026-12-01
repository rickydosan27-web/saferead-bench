"""Package the full evidence ZIP and the result summary JSON. Usage: python tools/package_evidence.py [run_dir=out/v2]"""
import sys as _sys
if len(_sys.argv) > 1 and _sys.argv[1] in ("-h", "--help"):
    print(__doc__)
    raise SystemExit(0)
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

full = Path(_sys.argv[1]) if len(_sys.argv) > 1 else Path("out/v2")
submission = Path("submission")
validation = json.loads((full / "validation.json").read_text(encoding="utf-8"))
evaluation = json.loads((full / "evaluation.json").read_text(encoding="utf-8"))
cache_files = sorted((full / "claude-cache").glob("*.json"))
cache = [json.loads(path.read_text(encoding="utf-8")) for path in cache_files]
cached_success = Counter(record["model"] for record in cache if "error" not in record)
known = sum((Decimal(str(record.get("cost_usd", 0))) for record in cache), Decimal(0))
cost = {"metered_usd": float(known), "requests": sum(cached_success.values()),
        "unique_requests": len(cache), "observed_failures": len(cache) - sum(cached_success.values()),
        "authorized_usd_total": 10, "run_cap_usd": 7,
        "note": "Metered total is the sum of saved unique request records, including the 20-request pilot. "
        "Costs are reported by the Claude CLI; usage ran on the entrant's Claude plan."}
(full / "cost.json").write_text(json.dumps(cost, indent=2) + "\n", encoding="utf-8")
summary = {key: val for key, val in evaluation.items() if key != "rows"}
summary["validation"] = validation
summary["cli_collection"] = cost
(submission / "Full evaluation summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
def build_archive():
    target = submission / "SafeRead Bench - Full evidence.zip"
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=6) as output:
        for name in ("report.html", "review.html", "review.csv", "review-key.csv",
                     "validation.json", "evaluation.json", "cost.json"):
            output.write(full / name, name)
        for folder in ("tasks", "review-images"):
            for file in sorted((full / folder).rglob("*")):
                if file.is_file():
                    output.write(file, file.relative_to(full).as_posix())
        for file in cache_files:
            output.write(file, file.relative_to(full).as_posix())
    with ZipFile(target) as output:
        bad = output.testzip()
        if bad:
            raise ValueError(f"ZIP CRC check failed: {bad}")
        print(f"{len(output.namelist())} files, {target.stat().st_size} bytes: {target}")
build_archive()
print(f"Unique CLI records {len(cache)}, focused spend USD {known:.4f}")

