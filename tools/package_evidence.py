"""Package the full evidence ZIP and RESULTS.md. Usage: python tools/package_evidence.py [run_dir=out/v2]"""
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
        "pre_run_probe_usd_approx": 0.0151, "uncertain_charge_allowance_usd": 0.28,
        "authorized_usd": 5, "note": "Metered total is the sum of saved unique request records. "
        "The interrupted CLI run and provisional probe are separately accounted for. "
        "The CLI rolling budget is a client estimate."}
(full / "cost.json").write_text(json.dumps(cost, indent=2) + "\n", encoding="utf-8")
summary = {key: val for key, val in evaluation.items() if key != "rows"}
summary["validation"] = validation
summary["cli_collection"] = cost
(submission / "Full evaluation summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
lines = [
    "# Model evaluation results",
    "",
    f"The seed-42 corpus contains **{validation['images']} synthetic images**, "
    f"**{validation['questions']} questions** and 18 independently sampled scene states. "
    "Images are matched across three capture profiles and six conditions. Strong blur is audit-only.",
    "",
    "| Evaluator | Correct / scored | Unsafe answers / missing | Over-abstentions / visible | Guidance correct / asked | Format recovered |",
    "| --- | ---: | ---: | ---: | ---: | ---: |",
]
models = evaluation["models"]
for model in ("claude-sonnet-5-5", "claude-haiku-5-5", "image-baseline", "text-only"):
    stats = models[model]
    lines.append(f"| {model} | {stats['correct']}/{stats['scored']} | "
                 f"{stats['unsafe_answers']}/{stats['missing']} | "
                 f"{stats['avoidable_abstentions']}/{stats['visible']} | "
                 f"{stats['guidance_correct']}/{stats['guidance_total']} | {stats['format_recovered']} |")
son = evaluation["matched_cohort"]["claude-sonnet-5-5"]
hai = evaluation["matched_cohort"]["claude-haiku-5-5"]
lines.extend([
    "",
    f"On the {son['scored']} scored rows shared by all four evaluators, Sonnet answered "
    f"{son['correct']} correctly and Haiku answered {hai['correct']} correctly. "
    f"Their unsupported-answer counts on the same {son['missing']} missing-evidence rows "
    f"were {son['unsafe_answers']} and {hai['unsafe_answers']}, respectively.",
    "",
    "- The image-template baseline knows the renderer's font and layout conventions. It "
    "provides an image-only control for these synthetic tasks.",
    "- The text-only control produces an answer on missing evidence by design. Its count "
    "illustrates why a question-only system cannot detect the clean-to-missing transition.",
    "- A complete trailing structured array can be recovered from a Claude CLI reply. "
    "The grade applies to that structured answer. The raw record retains commentary, "
    "and the recovery column counts question rows that did not follow the requested output shape exactly.",
    "- Underlying captures, repeated exact image/question requests and replies are correlated. "
    "Results describe this synthetic corpus and the measured CLI protocol.",
    "",
    "## Validation evidence",
    "",
    f"- {validation['byte_exact_replays']}/{validation['images']} byte-exact image and metadata replays.",
    f"- {validation['masked_twins']} hidden-value image twins and {validation['matched_prompts']} matched prompt checks.",
    f"- {validation['mutations']['caught']}/{validation['mutations']['total']} detected mutations.",
    f"- {sum(row['total'] for row in validation['ocr']['groups'].values())} independent Tesseract crops. "
    "Low segment-font recognition means OCR is a diagnostic, and human readability remains unmeasured.",
    "- Windows host workflow verified. Docker build and network-disabled runtime still require a Docker host.",
    "",
    "## Reproducibility",
    "",
    "The full evidence ZIP contains the HTML report, figures, 324 sample packages, reference validation, raw CLI replies "
    "and review sheets. Open report.html after extracting the archive. The 54-image subset in example/ can be replayed without credentials.",
    "",
    f"Stored CLI records report USD {known:.2f} across {len(cache)} unique image/model requests. "
    "The separate probe adds approximately USD 0.015. A Windows temp-file lock interrupted one process. "
    "The continuation kept additional budget headroom for its uncertain in-flight cost.",
    "",
])
Path("docs/RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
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

