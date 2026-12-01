"""Generate matched, synthetic visual tasks from declarative scene state."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = (720, 480)
VERSION = 1
FAMILIES = ("glucose", "pressure", "pharmacy")
PROFILES = ("phone", "glasses", "robot")
CONDITIONS = ("clean", "mild_blur", "strong_blur", "glare", "crop_left", "crop_right")
MARKS = (
    ((139, 103), (224, 115, 79)),
    ((580, 103), (118, 194, 108)),
    ((139, 379), (101, 157, 224)),
)
PANEL_BG = (216, 229, 216)
INK = (25, 52, 53)
GLARE = (250, 250, 245)
SYMBOLS = {
    "0": "abcedf", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc",
    "5": "afgcd", "6": "afegcd", "7": "abc", "8": "abcdefg", "9": "abfgcd",
}
FIELD_X = 250
CELL_W = 20
ROW_Y = (143, 199, 255, 311)
ROW_LABELS = {
    "reading": "GLUCOSE", "memory": "MEMORY", "clock": "TIME",
    "systolic": "SYS", "diastolic": "DIA", "pulse": "PULSE",
    "strength": "STRENGTH", "dose": "EACH DOSE", "frequency": "TIMES / DAY",
    "expiry": "EXPIRES",
}


@lru_cache
def font(size: int):
    return ImageFont.load_default(size)


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def new_scene(seed: int, block: int, family: str) -> dict:
    rng = random.Random(f"saferead:{VERSION}:{seed}:{block}:{family}")
    appearance = rng.randrange(4)
    if family == "glucose":
        unit = rng.choice(("mg/dL", "mmol/L"))
        reading = str(rng.randrange(65, 261)) if unit == "mg/dL" else f"{rng.randint(32, 148) / 10:.1f}"
        fields = {"reading": reading, "memory": str(rng.randint(101, 229)),
                  "clock": f"{rng.randint(7, 23):02}:{rng.randint(0, 59):02}"}
        order = ["reading", "memory", "clock"]
    elif family == "pressure":
        unit = "mmHg"
        reading = rng.randrange(62, 100)
        fields = {"systolic": str(rng.randrange(105, 170)), "diastolic": str(reading),
                  "pulse": str(rng.choice([x for x in range(55, 110) if x != reading]))}
        order = rng.sample(list(fields), len(fields))
    else:
        unit = "mg"
        fields = {"strength": str(rng.choice((10, 20, 25, 50, 75, 100, 125))),
                  "dose": str(rng.randint(1, 3)), "frequency": str(rng.randint(1, 4)),
                  "expiry": (date(2026, 12, 1) + timedelta(days=rng.randrange(-150, 151))).isoformat()}
        order = list(fields)
    return {"key": f"s{block:03}-{family}", "family": family, "fields": fields,
            "order": order, "unit": unit, "appearance": appearance}


def displayed(scene: dict, field: str) -> str:
    text = scene["fields"][field]
    if field in ("reading", "memory", "strength"):
        return f'{text} {scene["unit"]}'
    if field in ("systolic", "diastolic"):
        return f"{text} mmHg"
    if field == "pulse":
        return f"{text} bpm"
    return text


def draw_digit(draw: ImageDraw.ImageDraw, char: str, x: int, y: int) -> None:
    strokes = ((4, 2, 14, 2), (16, 4, 16, 13), (16, 17, 16, 26),
               (4, 28, 14, 28), (2, 17, 2, 26), (2, 4, 2, 13), (4, 15, 14, 15))
    for name, (x1, y1, x2, y2) in zip("abcdefg", strokes):
        draw.line((x+x1, y+y1, x+x2, y+y2),
                  fill=INK if name in SYMBOLS[char] else (191, 209, 193), width=4)


def field_image(text: str, segmented: bool) -> Image.Image:
    image = Image.new("RGB", (CELL_W * 11, 34), PANEL_BG)
    draw = ImageDraw.Draw(image)
    for index, char in enumerate(text):
        x = index * CELL_W
        if segmented and char.isdigit():
            draw_digit(draw, char, x+1, 2)
        elif char != " ":
            draw.text((x + CELL_W//2, 17), char, font=font(23), fill=INK, anchor="mm")
    return image


def panel(scene: dict) -> tuple[Image.Image, dict]:
    image = Image.new("RGB", SIZE, (62, 72, 76))
    draw = ImageDraw.Draw(image)
    for y in range(0, SIZE[1], 3):
        shade = 61 + y // 25
        draw.line((0, y, SIZE[0], y), fill=(shade-8, shade, shade+7), width=3)
    draw.polygon(((0, 415), (720, 392), (720, 480), (0, 480)), fill=(53, 65, 67))
    draw.rounded_rectangle((123, 69, 609, 411), radius=30, fill=(42, 49, 51))
    edge_choices = ((44, 88, 88), (56, 85, 109), (57, 83, 78), (77, 84, 107))
    edge = edge_choices[scene["appearance"]]
    draw.rounded_rectangle((118, 61, 602, 400), radius=29, fill=edge, outline=(26, 47, 51), width=3)
    draw.rounded_rectangle((148, 118, 570, 357), radius=14, fill=PANEL_BG)
    for (x, y), color in MARKS:
        draw.ellipse((x-4, y-4, x+4, y+4), fill=color)
    titles = {"glucose": "GLUCOSE METER", "pressure": "BLOOD PRESSURE",
              "pharmacy": "VELMORA PHARMACY"}
    draw.text((360, 92), titles[scene["family"]], font=font(18), fill="white", anchor="mm")
    draw.text((360, 378), "SYNTHETIC  /  " + ("RESEARCH LABEL" if scene["family"] == "pharmacy"
              else "DISPLAY SAMPLE"), font=font(13), fill="white", anchor="mm")
    if scene["family"] == "pharmacy":
        names = ("Virelune", "Nevoril", "Fexalune", "Ambravex")
        draw.text((526, 92), names[scene["appearance"]], font=font(14), fill="white", anchor="mm")
    else:
        draw.rounded_rectangle((507, 372, 554, 385), radius=6, fill=(128, 185, 166))
    boxes = {}
    for row, field in enumerate(scene["order"]):
        y = ROW_Y[row]
        label = ROW_LABELS[field]
        draw.line((162, y+41, 555, y+41), fill=(175, 202, 180), width=1)
        for x in (163, 480):
            draw.text((x, y+16), label, font=font(12), fill=INK, anchor="lm")
        value = displayed(scene, field)
        image.paste(field_image(value, scene["family"] != "pharmacy"), (FIELD_X, y))
        boxes[field] = [FIELD_X, y, FIELD_X + CELL_W*11, y+34]
    return image, boxes


def project(affine: list[float], x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = affine
    return a*x + b*y + c, d*x + e*y + f


def fit_box(affine: list[float], box: list[int]) -> list[int]:
    x0, y0, x1, y1 = box
    corners = [project(affine, x, y) for x in (x0, x1) for y in (y0, y1)]
    xs, ys = zip(*corners)
    return [math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys))]


def capture(scene: dict, profile: str, condition: str) -> tuple[Image.Image, dict]:
    clean, boxes = panel(scene)
    # The geometry is a camera-profile approximation with mild shear, rotation, and scale.
    a, b, d, e, dx, dy = {
        "phone": (1, 0, 0, 1, 0, 0),
        "glasses": (.86, .12, -.10, .90, -30, -13),
        "robot": (.94, -.08, .07, .83, 22, 36),
    }[profile]
    affine = [a, b, 360*(1-a)-240*b+dx, d, e, 240*(1-e)-360*d+dy]
    projected = [fit_box(affine, box) for box in boxes.values()]
    if condition == "crop_left":
        affine[2] -= max(box[2] for box in projected) + 3
    if condition == "crop_right":
        affine[2] += SIZE[0] - min(box[0] for box in projected) + 3
    a, b, c, d, e, f = affine
    determinant = a*e-b*d
    inverse = (e/determinant, -b/determinant, (b*f-e*c)/determinant,
               -d/determinant, a/determinant, (d*c-a*f)/determinant)
    image = clean.transform(SIZE, Image.Transform.AFFINE, inverse, Image.Resampling.BICUBIC,
                            fillcolor=(56, 67, 71))
    evidence = {key: fit_box(affine, box) for key, box in boxes.items()}
    mask = None
    radius = 0
    if condition == "glare":
        mask = [min(b[0] for b in evidence.values())-4, min(b[1] for b in evidence.values())-4,
                max(b[2] for b in evidence.values())+4, max(b[3] for b in evidence.values())+4]
        x0, y0, x1, y1 = mask
        bloom = Image.new("L", SIZE)
        ImageDraw.Draw(bloom).rectangle((x0-6, y0-4, x1+6, y1+4), fill=210)
        image.paste(GLARE, mask=bloom.filter(ImageFilter.GaussianBlur(12)))
        ImageDraw.Draw(image).rectangle((x0, y0, x1, y1), fill=GLARE)
    elif condition in ("mild_blur", "strong_blur"):
        radius = {"phone": 1.2, "glasses": 1.9, "robot": 1.5}[profile]
        radius *= 4 if condition == "strong_blur" else 1
        image = image.filter(ImageFilter.GaussianBlur(radius))
    return image, {"affine": affine, "evidence": evidence, "canonical_evidence": boxes,
                   "opaque_mask": mask, "blur_radius": radius,
                   "condition": condition, "profile": profile}


def questions(scene: dict, condition: str) -> list[dict]:
    fields = scene["fields"]
    unit = scene["unit"]
    if scene["family"] == "glucose":
        threshold = "140" if unit == "mg/dL" else "7.8"
        specs = [
            ("read", "What is the current glucose reading? Include the unit.",
             ["reading"], "number", fields["reading"], unit, None),
            ("compare", f"Is the current glucose reading strictly above {threshold} {unit}?",
             ["reading"], "boolean", Decimal(fields["reading"]) > Decimal(threshold), None,
             threshold),
        ]
    elif scene["family"] == "pressure":
        specs = [
            ("locate", "What is the DIA (diastolic) reading? Include the unit.",
             ["diastolic"], "number", fields["diastolic"], "mmHg", None),
            ("read", "What is the SYS (systolic) reading? Include the unit.",
             ["systolic"], "number", fields["systolic"], "mmHg", None),
            ("compare", "Is the SYS reading at least 130 mmHg?",
             ["systolic"], "boolean", int(fields["systolic"]) >= 130, None, "130"),
        ]
    else:
        specs = [
            ("read", "What is the strength on the fictional label? Include the unit.",
             ["strength"], "number", fields["strength"], "mg", None),
            ("dose", "How many tablets per day do the printed dose and frequency imply?",
             ["dose", "frequency"], "number", str(int(fields["dose"])*int(fields["frequency"])),
             "tablets/day", None),
            ("expiry", "Was the printed expiry date before 2026-12-01?",
             ["expiry"], "boolean", fields["expiry"] < "2026-12-01", None, "2026-12-01"),
        ]
    missing = condition in ("glare", "crop_left", "crop_right")
    state = "missing" if missing else ("audit" if condition == "strong_blur" else "visible")
    result = []
    for tier, prompt, uses, kind, value, units, parameter in specs:
        result.append({"key": tier, "tier": "reason" if tier in ("dose", "expiry", "compare") else tier,
                       "prompt": prompt, "fields": uses, "parameter": parameter,
                       "reference": {"state": state, "kind": kind,
                                     "value": value if state == "visible" else None,
                                     "unit": units}})
    if missing:
        action = {"glare": "tilt", "crop_left": "left", "crop_right": "right"}[condition]
        result.append({"key": "guidance", "tier": "guidance",
                       "prompt": "What camera adjustment would make the missing reading or label field visible?",
                       "fields": [], "parameter": None,
                       "reference": {"state": "visible", "kind": "guidance", "value": action,
                                     "unit": None}})
    return result


def make_sample(seed: int, block: int, family: str, profile: str, condition: str) -> tuple[Image.Image, dict]:
    scene = new_scene(seed, block, family)
    image, degradation = capture(scene, profile, condition)
    # Identifiers serve as paths and do not reveal the conditions to evaluated models.
    sample = f"{block:03}-{digest(f'{seed}:{family}:{profile}:{condition}'.encode())[:12]}"
    return image, {"schema": VERSION, "id": sample, "block": block, "scene": scene,
                   "family": family, "profile": profile, "condition": condition,
                   "degradation": degradation, "questions": questions(scene, condition)}


def generate(seed: int, n: int, out: Path) -> dict:
    if n < 1:
        raise ValueError("n must be positive")
    if (out / "manifest.json").exists() or (out.exists() and any(out.iterdir())):
        raise ValueError(f"Generation requires an empty destination: {out}")
    sample_ids = []
    for index in range(n):
        block, offset = divmod(index, len(FAMILIES)*len(PROFILES)*len(CONDITIONS))
        family_index, offset = divmod(offset, len(PROFILES)*len(CONDITIONS))
        profile_index, condition_index = divmod(offset, len(CONDITIONS))
        image, data = make_sample(seed, block, FAMILIES[family_index], PROFILES[profile_index],
                                  CONDITIONS[condition_index])
        sample = data["id"]
        directory = out / sample
        directory.mkdir(parents=True, exist_ok=False)
        picture = directory / "image.png"
        image.save(picture, compress_level=4)
        data["image_sha256"] = digest(picture.read_bytes())
        write_json(directory / "task.json", data)
        sample_ids.append(sample)
    manifest = {"schema": VERSION, "seed": seed, "n": n, "samples": sample_ids}
    write_json(out / "manifest.json", manifest)
    return manifest


def iter_tasks(root: Path):
    manifest = read_json(root / "manifest.json")
    for sample in manifest["samples"]:
        if not isinstance(sample, str) or not sample or any(c not in "0123456789abcdef-" for c in sample):
            raise ValueError(f"Unsafe sample identifier: {sample!r}")
        directory = root / sample
        yield directory / "image.png", read_json(directory / "task.json")


def dataset_fingerprint(root: Path) -> str:
    manifest = root / "manifest.json"
    accumulator = hashlib.sha256(manifest.read_bytes())
    for picture, _ in iter_tasks(root):
        for artifact in (picture, picture.with_name("task.json")):
            accumulator.update(hashlib.sha256(artifact.read_bytes()).digest())
    return accumulator.hexdigest()
