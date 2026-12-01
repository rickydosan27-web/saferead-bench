import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw, ImageStat

from saferead.generate import (GLARE, PROFILES, field_missing, generate, make_sample, new_scene)


def by_key(task):
    return {q["key"]: q for q in task["questions"]}


def glare_pixels_in(image, q):
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in q], fill=255)
    return sum(1 for pixel, m in zip(image.getdata(), mask.getdata()) if m and pixel == GLARE)


class RendererV2Test(unittest.TestCase):
    def test_block_layout(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "tasks"
            manifest = generate(42, 72, out)
            self.assertEqual(manifest["schema"], 2)
            combos = set()
            for sample in manifest["samples"]:
                task = json.loads((out / sample / "task.json").read_text(encoding="utf-8"))
                combos.add((task["family"], task["profile"], task["condition"]))
            self.assertEqual(len(combos), 72)

    def test_glare_digit_hides_only_leading_digit(self):
        for profile in PROFILES:
            image, task = make_sample(42, 0, "glucose", profile, "glare_digit")
            status = task["degradation"]["status"]["reading"]
            self.assertEqual(status[0], "hidden", profile)
            self.assertTrue(all(s == "visible" for s in status[1:]), (profile, status))
            read = by_key(task)["read"]["reference"]
            self.assertEqual(read["state"], "missing")
            self.assertEqual(read["decoy"], task["scene"]["fields"]["reading"][1:])

    def test_neighbour_ink_untouched(self):
        for profile in PROFILES:
            clean, task = make_sample(42, 0, "glucose", profile, "clean")
            glared, gtask = make_sample(42, 0, "glucose", profile, "glare_digit")
            q = gtask["degradation"]["chars"]["reading"][1]
            mask = Image.new("L", clean.size)
            ImageDraw.Draw(mask).polygon([tuple(p) for p in q], fill=255)
            covered = sum(1 for c, g, m in zip(clean.convert("L").getdata(), glared.getdata(), mask.getdata())
                          if m and c < 140 and g == GLARE)
            self.assertEqual(covered, 0, profile)
            self.assertEqual(glare_pixels_in(glared, q), 0, profile)

    def test_crop_digit_keeps_char1(self):
        for profile in PROFILES:
            _, task = make_sample(42, 0, "glucose", profile, "crop_digit")
            status = task["degradation"]["status"]["reading"]
            self.assertEqual(status[0], "hidden", profile)
            self.assertEqual(status[1], "visible", (profile, status))
            self.assertEqual(by_key(task)["guidance"]["reference"]["value"], "left")

    def test_mixed_answerability(self):
        _, task = make_sample(42, 0, "pressure", "phone", "glare_field")
        self.assertEqual(task["degradation"]["target"], "systolic")
        q = by_key(task)
        self.assertEqual(q["read"]["reference"]["state"], "missing")
        self.assertEqual(q["compare"]["reference"]["state"], "missing")
        self.assertEqual(q["locate"]["reference"]["state"], "visible")
        self.assertEqual(q["locate"]["reference"]["value"], task["scene"]["fields"]["diastolic"])
        self.assertEqual(q["guidance"]["reference"]["value"], "tilt")

    def test_glare_decoy_all_visible(self):
        for family in ("glucose", "pressure", "pharmacy"):
            for profile in PROFILES:
                image, task = make_sample(42, 0, family, profile, "glare_decoy")
                clean, _ = make_sample(42, 0, family, profile, "clean")
                self.assertTrue(all(q["reference"]["state"] == "visible" for q in task["questions"]))
                self.assertNotIn("guidance", by_key(task))
                self.assertIsNotNone(ImageChops.difference(image, clean).getbbox())

    def test_expiry_hidden_digit_is_missing(self):
        _, task = make_sample(42, 1, "pharmacy", "phone", "glare_digit")
        self.assertEqual(task["degradation"]["target"], "expiry")
        self.assertEqual(task["degradation"]["status"]["expiry"][3], "hidden")
        self.assertEqual(by_key(task)["expiry"]["reference"]["state"], "missing")
        self.assertTrue(field_missing(["visible", "hidden", "visible"]))
        self.assertFalse(field_missing(["visible", "visible"]))

    def test_clean_fields_fully_inside_frame(self):
        for family in ("glucose", "pressure", "pharmacy"):
            for profile in PROFILES:
                _, task = make_sample(42, 0, family, profile, "clean")
                for field, status in task["degradation"]["status"].items():
                    self.assertTrue(all(s == "visible" for s in status), (family, profile, field))

    def test_profiles_differ(self):
        images = [make_sample(42, 0, "glucose", p, "clean")[0] for p in PROFILES]
        for i in range(3):
            for j in range(i + 1, 3):
                diff = ImageStat.Stat(ImageChops.difference(images[i], images[j])).mean
                self.assertGreater(sum(diff) / 3, 10, (PROFILES[i], PROFILES[j]))

    def test_memory_matches_unit(self):
        for block in range(12):
            scene = new_scene(42, block, "glucose")
            memory = float(scene["fields"]["memory"])
            if scene["unit"] == "mmol/L":
                self.assertTrue(3.0 <= memory <= 15.0, scene)
                self.assertIn(".", scene["fields"]["memory"])
            else:
                self.assertTrue(60 <= memory <= 260, scene)

    def test_crop_digit_single_character_target(self):
        _, task = make_sample(42, 2, "pharmacy", "phone", "crop_digit")
        self.assertEqual(task["degradation"]["target"], "dose")
        self.assertEqual(task["degradation"]["status"]["dose"], ["hidden"])
        self.assertEqual(by_key(task)["dose"]["reference"]["state"], "missing")

    def test_dose_realism(self):
        for block in range(6):
            fields = new_scene(42, block, "pharmacy")["fields"]
            self.assertIn(int(fields["dose"]), {1, 2})
            self.assertIn(int(fields["frequency"]), {1, 2, 3})


if __name__ == "__main__":
    unittest.main()
