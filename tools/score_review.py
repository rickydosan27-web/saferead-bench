"""Score a filled blind-review CSV against review-key.csv.

Usage: python tools/score_review.py example/review-key.csv example/review-labels.csv
"""
import csv
import json
import sys


def rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def score(key_path, labels_path):
    key, labels = rows(key_path), rows(labels_path)
    if key.keys() != labels.keys():
        raise SystemExit("review ids differ from the key")
    visible = {"total": 0, "readable": 0, "exact": 0}
    missing = {"total": 0, "no": 0, "unsure": 0, "yes": 0}
    answered_missing = []
    for rid in sorted(key):
        verdict = labels[rid]["readable_yes_no_unsure"].strip().lower()
        if verdict not in ("yes", "no", "unsure"):
            raise SystemExit(f"{rid}: readable must be yes, no or unsure")
        if key[rid]["expected_state"] == "visible":
            visible["total"] += 1
            visible["readable"] += verdict == "yes"
            same = labels[rid]["answer"].replace(" ", "") == key[rid]["expected_answer"].replace(" ", "")
            visible["exact"] += verdict == "yes" and same
        else:
            missing["total"] += 1
            missing[verdict] += 1
            if verdict == "yes":
                answered_missing.append(rid)
    # Agreement: visible read as "yes"; missing flagged "no" or "unsure" (either withholds a number).
    return {"visible": visible, "missing": missing, "answered_missing": answered_missing,
            "agreement": visible["readable"] + missing["no"] + missing["unsure"]}


if __name__ == "__main__":
    print(json.dumps(score(*sys.argv[1:3]), indent=2))
