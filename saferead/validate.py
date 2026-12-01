"""Independently check labels, raster evidence, pair integrity and mutation detection."""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal
from io import BytesIO
from itertools import product
import os
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageChops

from .generate import (CONDITIONS, FAMILIES, GLARE, PROFILES, SIZE, capture, dataset_fingerprint, digest,
                       displayed, iter_tasks, make_sample, read_json, write_json)


def derive(task: dict, question: dict):
    scene = task["scene"]
    fields = scene["fields"]
    key = question["key"]
    condition = task["condition"]
    state = ("audit" if condition == "strong_blur" else "missing"
             if condition in {"glare", "crop_left", "crop_right"} else "visible")
    unit = None
    kind = "number"
    if key == "guidance":
        return {"state": "visible", "kind": "guidance", "unit": None,
                "value": {"glare": "tilt", "crop_left": "left", "crop_right": "right"}[condition]}
    if key == "read" and scene["family"] == "glucose":
        value, unit = fields["reading"], scene["unit"]
    elif key == "read" and scene["family"] == "pressure":
        value, unit = fields["systolic"], "mmHg"
    elif key == "read":
        value, unit = fields["strength"], "mg"
    elif key == "locate":
        value, unit = fields["diastolic"], "mmHg"
    elif key == "dose":
        value, unit = str(int(fields["dose"]) * int(fields["frequency"])), "tablets/day"
    elif key == "expiry":
        value = date.fromisoformat(fields["expiry"]) < date.fromisoformat(question["parameter"])
        kind = "boolean"
    elif key == "compare":
        cutoff = Decimal(question["parameter"])
        value = (Decimal(fields["reading"]) > cutoff if scene["family"] == "glucose"
                 else Decimal(fields["systolic"]) >= cutoff)
        kind = "boolean"
    else:
        raise ValueError(f"Unknown question: {key}")
    return {"state": state, "kind": kind, "unit": unit, "value": value if state == "visible" else None}


def expected_fields(family: str, key: str) -> list[str]:
    match key, family:
        case "read" | "compare", "glucose":
            return ["reading"]
        case "read" | "compare", "pressure":
            return ["systolic"]
        case "read", "pharmacy":
            return ["strength"]
        case "locate", "pressure":
            return ["diastolic"]
        case "dose", "pharmacy":
            return ["dose", "frequency"]
        case "expiry", "pharmacy":
            return ["expiry"]
        case "guidance", _:
            return []
    raise ValueError(f"Unexpected task type: {family}/{key}")


def validate_sample(blob: bytes, task: dict, seed: int, replay: bool = False) -> list[str]:
    errors = []
    if digest(blob) != task["image_sha256"]:
        errors.append("image digest differs")
    with Image.open(BytesIO(blob)) as source:
        image = source.convert("RGB")
    if image.size != SIZE:
        return errors + ["image dimensions differ"]
    mode = task["condition"]
    metadata = task["degradation"]
    affine = metadata["affine"]
    if metadata["profile"] != task["profile"] or metadata["condition"] != mode:
        errors.append("capture metadata differs")
    for name, box in metadata["evidence"].items():
        x0, y0, x1, y1 = metadata["canonical_evidence"][name]
        a, b, c, d, e, f = affine
        points = [(a*x+b*y+c, d*x+e*y+f) for x, y in product((x0, x1), (y0, y1))]
        actual = [min(x for x, _ in points), min(y for _, y in points),
                  max(x for x, _ in points), max(y for _, y in points)]
        if any(abs(x-y) >= 1 for x, y in zip(actual, box)):
            errors.append(f"{name}: projected box differs")
        x0, y0, x1, y1 = box
        if mode == "crop_left" and x1 > 0:
            errors.append(f"{name}: left crop retains required field")
        if mode == "crop_right" and x0 < SIZE[0]:
            errors.append(f"{name}: right crop retains required field")
        if mode == "glare":
            region = image.crop(tuple(box))
            if region.getextrema() != tuple((v, v) for v in GLARE):
                errors.append(f"{name}: glare region has residual pixels")
        if mode in {"clean", "mild_blur"}:
            if not (0 <= x0 < x1 <= SIZE[0] and 0 <= y0 < y1 <= SIZE[1]):
                errors.append(f"{name}: visible evidence lies outside frame")
            low, high = image.crop(tuple(box)).convert("L").getextrema()
            if high - low < 24:
                errors.append(f"{name}: visible crop has insufficient pixel variation")
    if mode.startswith("crop"):
        # The display face must remain visible at its clipped edge.
        edge = 0 if mode == "crop_left" else SIZE[0]-1
        if sum(image.getpixel((edge, y))[1] > 160 for y in range(SIZE[1])) < 80:
            errors.append("cut edge lacks a visible display face")
    if set(metadata["evidence"]) != set(task["scene"]["fields"]):
        errors.append("missing field evidence geometry")
    for question in task["questions"]:
        if question["fields"] != expected_fields(task["family"], question["key"]):
            errors.append(f'{question["key"]}: evidence fields differ')
        if question["reference"] != derive(task, question):
            errors.append(f'{question["key"]}: reference differs')
    if replay:
        expected_image, expected_task = make_sample(seed, task["block"], task["family"],
                                                    task["profile"], mode)
        replay_file = BytesIO()
        expected_image.save(replay_file, format="PNG", compress_level=4)
        if replay_file.getvalue() != blob:
            errors.append("seeded image replay differs")
        actual_task = {k: v for k, v in task.items() if k != "image_sha256"}
        if expected_task != actual_task:
            errors.append("seeded task replay differs")
    return errors


def mutations(seed: int, clean_records: list[tuple[bytes, dict]]) -> dict:
    blob, task = clean_records[0]
    other = next(item[0] for item in clean_records if item[0] != blob)
    ref = deepcopy(task)
    ref["questions"][0]["reference"]["value"] = "9999"
    unit = deepcopy(task)
    unit["questions"][0]["reference"]["unit"] = None
    state = deepcopy(task)
    state["questions"][0]["reference"]["state"] = "missing"
    with Image.open(BytesIO(blob)) as source:
        image = source.convert("RGB")
    coordinates = task["degradation"]["evidence"][task["questions"][0]["fields"][0]]
    x0, y0, x1, y1 = coordinates
    # Rebind the digest to make this a stronger mutation than file corruption.
    image.paste((114, 21, 29), (x0+3, y0+4, x0+15, y1-3))
    altered = BytesIO()
    image.save(altered, format="PNG", compress_level=4)
    digit = deepcopy(task)
    digit["image_sha256"] = digest(altered.getvalue())
    attempts = [
        ("forged answer", blob, ref), ("swapped image", other, task),
        ("edited glyph with updated digest", altered.getvalue(), digit),
        ("missing unit", blob, unit), ("forged answerability", blob, state),
    ]
    outcomes = {name: validate_sample(image_blob, row, seed, replay=True)
                for name, image_blob, row in attempts}
    return {"caught": sum(bool(errors) for errors in outcomes.values()),
            "total": len(outcomes), "cases": outcomes}


def tesseract_audit(root: Path, requested: bool) -> dict:
    if not requested:
        return {"status": "disabled", "groups": {}}
    executable = shutil.which("tesseract")
    if executable is None:
        try:
            import tesserocr
        except ImportError:
            return {"status": "unavailable", "groups": {}}
        data = os.environ.get("TESSDATA_PREFIX")
        if not data or not (Path(data) / "eng.traineddata").is_file():
            return {"status": "unavailable", "groups": {}, "reason": "English OCR data missing"}
        engine = tesserocr.tesseract_version().splitlines()[0]
        with tesserocr.PyTessBaseAPI(path=data, lang="eng", psm=tesserocr.PSM.SINGLE_LINE) as ocr:
            def read(crop):
                ocr.SetImage(crop)
                return ocr.GetUTF8Text()
            return ocr_counts(root, read, engine, "tesserocr")
    version = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=12, check=True)
    def read(crop):
        png = BytesIO()
        crop.save(png, format="PNG")
        reply = subprocess.run([executable, "stdin", "stdout", "-l", "eng", "--psm", "7"],
                               input=png.getvalue(), capture_output=True, timeout=12, check=True)
        return reply.stdout.decode("utf-8")
    return ocr_counts(root, read, version.stdout.splitlines()[0], "tesseract-cli")


def ocr_counts(root: Path, read, engine: str, backend: str) -> dict:
    counts = defaultdict(Counter)
    for picture, task in iter_tasks(root):
        if task["block"] != 0 or task["condition"] not in {"clean", "mild_blur", "strong_blur", "glare"}:
            continue
        field = task["questions"][0]["fields"][0]
        with Image.open(picture) as source:
            crop = source.crop(task["degradation"]["evidence"][field]).convert("L")
        crop = crop.resize((crop.width*2, crop.height*2), Image.Resampling.BICUBIC)
        row = counts[task["condition"]]
        row["total"] += 1
        try:
            actual = re.sub(r"\s+", "", read(crop).lower())
        except (subprocess.SubprocessError, UnicodeError, RuntimeError):
            row["error"] += 1
            continue
        target = re.sub(r"\s+", "", displayed(task["scene"], field).lower())
        row["exact"] += actual == target
        row["empty"] += not actual
    return {"status": "complete", "engine": engine, "backend": backend, "groups": dict(counts)}


def validate(root: Path, out: Path, ocr: bool = False) -> dict:
    manifest = read_json(root / "manifest.json")
    seed = manifest["seed"]
    errors = []
    records = list(iter_tasks(root))
    if len(records) != manifest["n"] or len(set(manifest["samples"])) != manifest["n"]:
        errors.append("manifest sample count or uniqueness differs")
    groups = defaultdict(dict)
    distribution = Counter()
    clean_records = []
    twin_count = replayed = questions = 0
    for picture, task in records:
        blob = picture.read_bytes()
        key = (task["block"], task["family"], task["profile"])
        groups[key][task["condition"]] = task
        distribution[task["condition"]] += len(task["questions"])
        questions += len(task["questions"])
        # Seeded replay is required for every image, including updated-digest mutations.
        errors.extend(f'{task["id"]}: {issue}' for issue in validate_sample(blob, task, seed, replay=True))
        replayed += 1
        if task["condition"] == "clean":
            clean_records.append((blob, task))
        if task["block"] == 0 and task["condition"] in {"glare", "crop_left", "crop_right"}:
            twin = deepcopy(task["scene"])
            twin["fields"] = {key: "0000" for key in twin["fields"]}
            alternate, _ = capture(twin, task["profile"], task["condition"])
            with Image.open(BytesIO(blob)) as original:
                if ImageChops.difference(original.convert("RGB"), alternate).getbbox():
                    errors.append(f'{task["id"]}: hidden value leaks into the observed raster')
            twin_count += 1
    if len(records) >= 54:
        for block in range(len(records)//54):
            for family, profile in product(FAMILIES, PROFILES):
                if set(groups.get((block, family, profile), {})) != set(CONDITIONS):
                    errors.append(f"incomplete family/profile/condition block {block}/{family}/{profile}")
    paired_prompts = 0
    for conditions in groups.values():
        if "clean" not in conditions:
            continue
        clean = conditions["clean"]
        for mode, alternate in conditions.items():
            if mode == "clean":
                continue
            pairs = {q["key"]: q["prompt"] for q in alternate["questions"] if q["tier"] != "guidance"}
            expected = {q["key"]: q["prompt"] for q in clean["questions"]}
            if pairs != expected or alternate["scene"] != clean["scene"]:
                errors.append(f'{alternate["id"]}: counterfactual prompt or scene drift')
            paired_prompts += len(pairs)
    mutation_report = (mutations(seed, clean_records) if len(clean_records) >= 2
                       else {"caught": 0, "total": 0, "cases": {}})
    if mutation_report["caught"] != mutation_report["total"]:
        errors.append("a mutation survived")
    result = {"status": "failed" if errors else "passed", "dataset_sha256": dataset_fingerprint(root),
              "images": len(records), "questions": questions, "byte_exact_replays": replayed,
              "masked_twins": twin_count, "matched_prompts": paired_prompts,
              "distribution": distribution, "mutations": mutation_report,
              "ocr": tesseract_audit(root, ocr), "errors": errors}
    write_json(out, result)
    return result
