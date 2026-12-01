"""Image-only template OCR and a deliberately uninformed text control."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from functools import lru_cache
from statistics import median
import json
import re

from PIL import Image, ImageChops, ImageDraw, ImageStat

from .generate import CELL_W, FIELD_X, GLARE, MARKS, PANEL_BG, ROW_Y, field_image, font
from .geometry import solve_homography


def respond(value=None, unit=None) -> str:
    return json.dumps({"can_answer": value is not None, "answer": value, "unit": unit})


def control(prompt: str) -> str:
    """The prior never receives images, references, capture conditions or identifiers."""
    lower = prompt.lower()
    if "adjustment" in lower:
        return respond("tilt")
    if lower.startswith(("is ", "was ")):
        return respond(False)
    if "tablets per day" in lower:
        return respond(2, "tablets/day")
    if "dia " in lower:
        return respond(80, "mmHg")
    if "sys " in lower:
        return respond(120, "mmHg")
    if "glucose" in lower:
        return respond(100, "mg/dL")
    return respond(25, "mg")


def locate_markers(image: Image.Image):
    pixels = image.load()
    hits = [[], [], [], []]
    for y in range(4, 476, 2):
        for x in range(4, 716, 2):
            red, green, blue = pixels[x, y]
            if red > blue + 90 and green > blue + 70 and abs(red - green) < 50:
                hits[3].append((x, y))
            elif red > green + 45 and green > blue + 12:
                hits[0].append((x, y))
            elif green > red + 34 and green > blue + 38:
                hits[1].append((x, y))
            elif blue > red + 80 and blue > green + 45:
                hits[2].append((x, y))
    if any(len(mark) < 2 or len(mark) > 42 for mark in hits):
        return None
    # Median, not mean: a few stray pixels in a vignetted corner must not drag a centroid.
    return tuple(tuple(median(axis) for axis in zip(*mark)) for mark in hits)


@lru_cache
def character_shapes(segmented: bool):
    return {
        char: field_image(char, segmented).crop((0, 0, CELL_W, 34)).convert("L")
        for char in " 0123456789.-/:mgdLHolbp"
    }


@lru_cache
def row_labels():
    shapes = {}
    for label in ("GLUCOSE", "MEMORY", "TIME", "SYS", "DIA", "PULSE", "STRENGTH",
                  "EACH DOSE", "TIMES / DAY", "EXPIRES"):
        image = Image.new("RGB", (79, 34), PANEL_BG)
        ImageDraw.Draw(image).text((0, 16), label, font=font(12), fill=(25, 52, 53), anchor="lm")
        shapes[label] = image.convert("L")
    return shapes


def matches(crop, templates, max_error, min_gap):
    scores = sorted((ImageStat.Stat(ImageChops.difference(crop, image)).mean[0], key)
                    for key, image in templates.items())
    if scores[0][0] > max_error or scores[1][0] - scores[0][0] < min_gap:
        return None
    return scores[0][1]


def read_panel(image: Image.Image, segmented: bool) -> dict[str, str]:
    points = locate_markers(image)
    if points is None:
        return {}
    coefficients = solve_homography([mark[0] for mark in MARKS], list(points))
    rectified = image.transform(image.size, Image.Transform.PERSPECTIVE, coefficients,
                                Image.Resampling.BILINEAR).convert("L")
    # Undo profile lighting: scale so the blank strip above the rows matches the panel colour.
    blank = ImageStat.Stat(rectified.crop((300, 122, 500, 136))).mean[0] or 1
    factor = sum(PANEL_BG) / 3 / blank
    raw = rectified
    rectified = rectified.point(lambda v: min(255, int(v * factor)))
    fields = {}
    for y in ROW_Y:
        label = (matches(rectified.crop((163, y, 242, y+34)), row_labels(), 33, .5)
                 or matches(rectified.crop((480, y, 559, y+34)), row_labels(), 33, .5))
        if label is None:
            continue
        field = []
        for x in range(FIELD_X, FIELD_X+CELL_W*11, CELL_W):
            crop = rectified.crop((x, y, x+CELL_W, y+34))
            if sum(raw.crop((x, y, x+CELL_W, y+34)).histogram()[245:]) > 0.3 * CELL_W * 34:
                field.append("?")
                continue
            ink = sum(count for count in crop.histogram()[:153])
            if ink <= 3:
                field.append(" ")
                continue
            char = matches(crop, character_shapes(segmented), 39, .20)
            field.append(char if char is not None else "?")
        fields[label] = "".join(field).strip()
    return fields


def adjustment(image: Image.Image) -> str | None:
    left = sum(image.getpixel((0, y))[1] > 160 for y in range(image.height))
    right = sum(image.getpixel((image.width-1, y))[1] > 160 for y in range(image.height))
    if left > 90 and right < 25:
        return "left"
    if right > 90 and left < 25:
        return "right"
    if sum(pixel == GLARE for pixel in image.getdata()) >= 40:
        return "tilt"
    return None


def vision(image: Image.Image, prompts: list[str]) -> list[str]:
    action = adjustment(image)
    pharmacy = any("printed" in query or "fictional label" in query for query in prompts)
    fields = read_panel(image, not pharmacy)
    return [vision_answer(query, action, fields) for query in prompts]


def vision_answer(prompt: str, action: str | None, fields: dict[str, str]) -> str:
    lower = prompt.lower()
    if "adjustment" in lower:
        return respond(action)
    if "tablets per day" in lower:
        dose = fields.get("EACH DOSE", "")
        times = fields.get("TIMES / DAY", "")
        return respond(int(dose)*int(times), "tablets/day") if dose.isdigit() and times.isdigit() else respond()
    if "expiry date" in lower:
        try:
            expiry = date.fromisoformat(fields.get("EXPIRES", ""))
        except ValueError:
            return respond()
        cutoff = date.fromisoformat(re.search(r"\d{4}-\d{2}-\d{2}", prompt).group())
        return respond(expiry < cutoff)
    label = ("GLUCOSE" if "glucose" in lower else "DIA" if "dia " in lower else
             "SYS" if "sys " in lower else "STRENGTH")
    value = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mg/dL|mmol/L|mmHg|mg)", fields.get(label, ""))
    if value is None:
        return respond()
    number, unit = value.groups()
    if lower.startswith("is "):
        target = Decimal(re.search(r"\d+(?:\.\d+)?", prompt).group())
        if unit not in prompt:
            return respond()
        actual = Decimal(number)
        return respond(actual > target if "strictly" in lower else actual >= target)
    return respond(number, unit)
