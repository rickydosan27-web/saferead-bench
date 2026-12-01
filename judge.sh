#!/bin/sh
set -eu
out=$(mktemp -d "${1:-/results}/run.XXXXXX")
python -m unittest discover -s tests -v
python -m saferead generate --seed 42 --n 72 --out "$out/tasks"
python -m saferead validate "$out/tasks" --ocr --out "$out/validation.json"
python -m saferead evaluate "$out/tasks" --models image-baseline text-only --out "$out/evaluation.json"
python -m saferead report "$out/tasks" --validation "$out/validation.json" --evaluation "$out/evaluation.json" --out "$out/report.html"
printf '%s\n' "Judge artifacts: $out"
