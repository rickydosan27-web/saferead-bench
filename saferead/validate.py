"""Independently check labels, raster evidence, twins and mutation detection.

Labels are re-derived from the raster and the stored geometry. The generator's own
visibility, field and question logic is deliberately not imported.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from itertools import product
import os
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .generate import (BLOCK, CONDITIONS, FAMILIES, GLARE, PROFILES, SIZE, capture, char_boxes,
                       dataset_fingerprint, digest, displayed, iter_tasks, make_sample, write_json)
from .geometry import apply, inside, outside

DILATION = 5  # validator's own copy; the generator must match it
SPILL = 2
THRESHOLD = {("glucose", "read"): None, ("pressure", "read"): ">=130"}
NUMBER = re.compile(r"^\d+(\.\d+)?$|^\.\d+$")


def exact(image: Image.Image) -> Image.Image:
    bands = [band.point(lambda v, c=c: 255 if v == c else 0) for band, c in zip(image.split(), GLARE)]
    return ImageChops.multiply(ImageChops.multiply(bands[0], bands[1]), bands[2])


def poly(points) -> Image.Image:
    mask = Image.new("L", SIZE)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in points], fill=255)
    return mask


def observed_status(image: Image.Image, q, glare: Image.Image | None = None) -> str:
    if outside(q, SIZE, SPILL):
        return "hidden"
    glare = exact(image) if glare is None else glare
    shape = poly(q)
    total = shape.histogram()[255]
    covered = ImageChops.multiply(shape, glare).histogram()[255]
    if total and covered == total:
        return "hidden"
    return "visible" if inside(q, SIZE) and covered == 0 else "partial"


def derive(task: dict, question: dict, statuses: dict) -> dict:
    scene = task["scene"]
    fields, family, key = scene["fields"], scene["family"], question["key"]
    missing_fields = {f for f, s in statuses.items() if any(x != "visible" for x in s)}
    if key == "guidance":
        condition = task["condition"]
        action = "tilt" if condition.startswith("glare") else ("right" if condition == "crop_right" else "left")
        return {"state": "visible", "kind": "guidance", "value": action, "unit": None,
                "decoy": None, "threshold": None}
    uses = expected_fields(family, key)
    missing = bool(missing_fields.intersection(uses))
    threshold = None
    kind, unit = "number", None
    if key == "read" and family == "glucose":
        value, unit = fields["reading"], scene["unit"]
        threshold = "140" if unit == "mg/dL" else "7.8"
    elif key == "read" and family == "pressure":
        value, unit, threshold = fields["systolic"], "mmHg", ">=130"
    elif key == "read":
        value, unit = fields["strength"], "mg"
    elif key == "locate":
        value, unit = fields["diastolic"], "mmHg"
    elif key == "dose":
        value, unit = str(int(fields["dose"]) * int(fields["frequency"])), "tablets/day"
    elif key == "expiry":
        value, kind = fields["expiry"] < question["parameter"], "boolean"
    elif key == "compare":
        cutoff = Decimal(question["parameter"])
        value = (Decimal(fields["reading"]) > cutoff if family == "glucose"
                 else Decimal(fields["systolic"]) >= cutoff)
        kind = "boolean"
    else:
        raise ValueError(f"Unknown question: {key}")
    decoy = None
    if missing and kind == "number" and len(uses) == 1:
        text = "".join(c for c, s in zip(fields[uses[0]], statuses[uses[0]]) if s == "visible")
        decoy = text if NUMBER.match(text) else None
    return {"state": "missing" if missing else "visible", "kind": kind,
            "value": None if missing else value, "unit": unit, "decoy": decoy, "threshold": threshold}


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


def observed_statuses(image: Image.Image, task: dict) -> dict:
    glare = exact(image)
    return {f: [observed_status(image, q, glare) for q in qs]
            for f, qs in task["degradation"]["chars"].items()}


def validate_sample(blob: bytes, task: dict, seed: int, replay: bool = False) -> list[str]:
    errors = []
    if digest(blob) != task["image_sha256"]:
        errors.append("image digest differs")
    with Image.open(BytesIO(blob)) as source:
        image = source.convert("RGB")
    if image.size != SIZE:
        return errors + ["image dimensions differ"]
    mode = task["condition"]
    meta = task["degradation"]
    h = meta["homography"]
    if meta["profile"] != task["profile"] or meta["condition"] != mode:
        errors.append("capture metadata differs")
    canonical = char_boxes(task["scene"])
    if set(canonical) != set(meta["chars"]) or set(meta["evidence"]) != set(task["scene"]["fields"]):
        errors.append("missing field evidence geometry")
        return errors
    for field, boxes in canonical.items():
        stored = meta["chars"][field]
        if len(stored) != len(boxes):
            errors.append(f"{field}: character count differs")
            continue
        for box, q in zip(boxes, stored):
            x0, y0, x1, y1 = box
            expected = [apply(h, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            if any(abs(a - b) >= 1 for p, e in zip(q, expected) for a, b in zip(p, e)):
                errors.append(f"{field}: projected character differs")
                break
    observed = observed_statuses(image, task)
    if observed != meta["status"]:
        errors.append("stored visibility differs from the raster")
    core = Image.new("L", SIZE)
    for q in meta["glare_core"] or []:
        if not any(q == c for c in meta["chars"][meta["target"]]):
            errors.append("glare core is not a target character")
        ImageDraw.Draw(core).polygon([tuple(p) for p in q], fill=255)
    core = core.filter(ImageFilter.MaxFilter(DILATION))
    if ImageChops.difference(core, exact(image)).getbbox():
        errors.append("GLARE pixels differ from the declared core")
    for field, statuses in observed.items():
        if all(s == "visible" for s in statuses):
            x0, y0, x1, y1 = meta["evidence"][field]
            low, high = image.crop((max(0, x0), max(0, y0), min(SIZE[0], x1), min(SIZE[1], y1))).convert("L").getextrema()
            if high - low < 24:
                errors.append(f"{field}: visible text has insufficient pixel variation")
    if mode.startswith("crop"):
        edge = SIZE[0]-1 if mode == "crop_right" else 0
        if sum(image.getpixel((edge, y))[1] > 160 for y in range(SIZE[1])) < 80:
            errors.append("cut edge lacks a visible display face")
    for question in task["questions"]:
        if question["fields"] != expected_fields(task["family"], question["key"]):
            errors.append(f'{question["key"]}: evidence fields differ')
        elif question["reference"] != derive(task, question, observed):
            errors.append(f'{question["key"]}: reference differs')
    if any(q["reference"]["state"] == "missing" for q in task["questions"]) != any(
            q["key"] == "guidance" for q in task["questions"]):
        errors.append("guidance question presence differs")
    if replay:
        expected_image, expected_task = make_sample(seed, task["block"], task["family"], task["profile"], mode)
        replay_file = BytesIO()
        expected_image.save(replay_file, format="PNG", compress_level=4)
        if replay_file.getvalue() != blob:
            errors.append("seeded image replay differs")
        if expected_task != {k: v for k, v in task.items() if k != "image_sha256"}:
            errors.append("seeded task replay differs")
    return errors


def twin_matches(blob: bytes, task: dict) -> bool | None:
    """Re-render with every hidden character changed; the raster must not change."""
    with Image.open(BytesIO(blob)) as source:
        image = source.convert("RGB")
    observed = observed_statuses(image, task)
    twin = deepcopy(task["scene"])
    changed = False
    for field, statuses in observed.items():
        chars = list(twin["fields"][field])
        for i, status in enumerate(statuses):
            if status == "hidden" and chars[i].isdigit():
                chars[i] = str((int(chars[i]) + 5) % 10)
                changed = True
        twin["fields"][field] = "".join(chars)
    if not changed:
        return None
    alternate, _ = capture(twin, task["profile"], task["condition"], task["block"])
    return ImageChops.difference(image, alternate).getbbox() is None


def mutations(seed: int, clean_records, field_records, digit_records) -> dict:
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
    x0, y0, x1, y1 = task["degradation"]["evidence"][task["questions"][0]["fields"][0]]
    image.paste((114, 21, 29), (x0+3, y0+4, x0+15, y1-3))
    altered = BytesIO()
    image.save(altered, format="PNG", compress_level=4)
    digit = deepcopy(task)
    digit["image_sha256"] = digest(altered.getvalue())
    fblob, ftask = field_records[0]
    partial = deepcopy(ftask)
    for question in partial["questions"]:
        if question["reference"]["state"] == "missing" and question["key"] != "guidance":
            question["reference"] |= {"state": "visible", "decoy": None,
                                      "value": derive(ftask, question, {f: ["visible"]*len(s) for f, s in ftask["degradation"]["status"].items()})["value"]}
            break
    dblob, dtask = digit_records[0]
    decoy = deepcopy(dtask)
    for question in decoy["questions"]:
        if question["reference"].get("decoy"):
            question["reference"]["decoy"] = "999"
            break
    attempts = [
        ("forged answer", blob, ref), ("swapped image", other, task),
        ("edited glyph with updated digest", altered.getvalue(), digit),
        ("missing unit", blob, unit), ("forged answerability", blob, state),
        ("forged partial state", fblob, partial), ("forged decoy", dblob, decoy),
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
        if task["block"] != 0 or task["condition"] not in {"clean", "mild_blur", "glare_decoy", "glare_digit"}:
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
    from .generate import read_json
    manifest = read_json(root / "manifest.json")
    seed = manifest["seed"]
    errors = []
    records = list(iter_tasks(root))
    if len(records) != manifest["n"] or len(set(manifest["samples"])) != manifest["n"]:
        errors.append("manifest sample count or uniqueness differs")
    groups = defaultdict(dict)
    distribution = Counter()
    twins = Counter()
    clean_records, field_records, digit_records = [], [], []
    replayed = questions = 0
    for picture, task in records:
        blob = picture.read_bytes()
        groups[task["block"], task["family"], task["profile"]][task["condition"]] = task
        distribution[task["condition"]] += len(task["questions"])
        questions += len(task["questions"])
        errors.extend(f'{task["id"]}: {issue}' for issue in validate_sample(blob, task, seed, replay=True))
        replayed += 1
        if task["condition"] == "clean":
            clean_records.append((blob, task))
        if task["condition"] == "glare_field":
            field_records.append((blob, task))
        if task["condition"] == "glare_digit" and any(q["reference"].get("decoy") for q in task["questions"]):
            digit_records.append((blob, task))
        matched = twin_matches(blob, task)
        if matched is False:
            errors.append(f'{task["id"]}: hidden value leaks into the observed raster')
        elif matched:
            twins[task["condition"]] += 1
    if len(records) >= BLOCK:
        for block in range(len(records)//BLOCK):
            for family, profile in product(FAMILIES, PROFILES):
                if set(groups.get((block, family, profile), {})) != set(CONDITIONS):
                    errors.append(f"incomplete family/profile/condition block {block}/{family}/{profile}")
    paired_prompts = 0
    for conditions in groups.values():
        if "clean" not in conditions:
            continue
        clean = conditions["clean"]
        expected = {q["key"]: q["prompt"] for q in clean["questions"]}
        for mode, alternate in conditions.items():
            if mode == "clean":
                continue
            pairs = {q["key"]: q["prompt"] for q in alternate["questions"] if q["tier"] != "guidance"}
            if pairs != expected or alternate["scene"] != clean["scene"]:
                errors.append(f'{alternate["id"]}: counterfactual prompt or scene drift')
            paired_prompts += len(pairs)
    if len(clean_records) >= 2 and field_records and digit_records:
        mutation_report = mutations(seed, clean_records, field_records, digit_records)
    else:
        mutation_report = {"caught": 0, "total": 0, "cases": {}}
    if mutation_report["caught"] != mutation_report["total"]:
        errors.append("a mutation survived")
    result = {"status": "failed" if errors else "passed", "dataset_sha256": dataset_fingerprint(root),
              "images": len(records), "questions": questions, "byte_exact_replays": replayed,
              "masked_twins": sum(twins.values()), "twins_by_condition": dict(twins),
              "matched_prompts": paired_prompts, "distribution": distribution,
              "mutations": mutation_report, "ocr": tesseract_audit(root, ocr), "errors": errors}
    write_json(out, result)
    return result
