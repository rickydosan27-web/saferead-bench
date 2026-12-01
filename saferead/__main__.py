"""SafeRead Bench command line."""

import argparse
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .evaluate import MODELS, evaluate
from .generate import generate
from .report import report
from .validate import validate


def count(value):
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return result


def money(value):
    try:
        return Decimal(value)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("expected a USD amount") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    gen = actions.add_parser("generate")
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--n", type=count, default=54, help="number of images")
    gen.add_argument("--out", type=Path, required=True)
    val = actions.add_parser("validate")
    val.add_argument("tasks", type=Path)
    val.add_argument("--out", type=Path, required=True)
    val.add_argument("--ocr", action="store_true", help="run the optional Tesseract audit")
    ev = actions.add_parser("evaluate")
    ev.add_argument("tasks", type=Path)
    ev.add_argument("--models", nargs="+", choices=MODELS, required=True)
    ev.add_argument("--out", type=Path, required=True)
    ev.add_argument("--cache", type=Path)
    ev.add_argument("--cli-cache", type=Path, help="replay separately recorded Claude CLI replies")
    ev.add_argument("--live", action="store_true")
    ev.add_argument("--max-calls", type=count, default=0)
    ev.add_argument("--max-samples", type=count)
    ev.add_argument("--budget-usd", type=money, default=Decimal("0"))
    rep = actions.add_parser("report")
    rep.add_argument("tasks", type=Path)
    rep.add_argument("--validation", type=Path, required=True)
    rep.add_argument("--evaluation", type=Path, required=True)
    rep.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "generate":
            manifest = generate(args.seed, args.n, args.out)
            print(f"Generated {manifest['n']} images at {args.out}")
        elif args.command == "validate":
            results = validate(args.tasks, args.out, args.ocr)
            print(f"Validation {results['status']}: {results['images']} images, "
                  f"{results['questions']} questions, {results['mutations']['caught']}/"
                  f"{results['mutations']['total']} mutations caught, OCR {results['ocr']['status']}")
            for issue in results["errors"]:
                print(issue)
            return results["status"] != "passed"
        elif args.command == "evaluate":
            result = evaluate(args.tasks, args.models, args.out, args.cache or args.out.parent / "cache",
                              args.live, args.max_calls, args.budget_usd, args.max_samples, args.cli_cache)
            for name, summary in result["models"].items():
                print(f"{name}: {summary['correct']}/{summary['scored']} correct, "
                      f"{summary['outcomes']['unavailable']} unavailable, "
                      f"{summary['outcomes']['transport_error']} transport errors")
            if args.live:
                errors = {row["error"] for row in result["rows"] if row["error"]}
                if errors:
                    print("Provider errors: " + ", ".join(sorted(errors)))
                    return 1
        else:
            report(args.tasks, args.validation, args.evaluation, args.out)
            print(f"Report: {args.out}")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{args.command}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
