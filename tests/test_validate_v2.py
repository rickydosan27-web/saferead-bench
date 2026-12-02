from copy import deepcopy
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from saferead import generate as gen
from saferead.validate import validate, validate_sample


def png(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=4)
    return buffer.getvalue()


def sample(family, profile, condition, block=0):
    image, task = gen.make_sample(42, block, family, profile, condition)
    blob = png(image)
    task["image_sha256"] = gen.digest(blob)
    return image, blob, task


class ValidatorV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        root = Path(cls.directory.name)
        gen.generate(42, 72, root / "tasks")
        cls.result = validate(root / "tasks", root / "validation.json")

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_valid_block_passes(self):
        self.assertEqual(self.result["errors"], [])
        self.assertEqual(self.result["status"], "passed")
        self.assertEqual(self.result["mutations"]["total"], 7)
        self.assertEqual(self.result["mutations"]["caught"], 7)

    def test_twins_identical_all_conditions(self):
        twins = self.result["twins_by_condition"]
        for condition in ("glare_field", "glare_digit", "crop_left", "crop_right", "crop_digit"):
            self.assertGreater(twins.get(condition, 0), 0, condition)

    def test_glare_pixels_equal_core(self):
        image, blob, task = sample("glucose", "phone", "glare_digit")
        self.assertEqual(validate_sample(blob, task, 42), [])
        image.putpixel((5, 5), gen.GLARE)
        stray = png(image)
        forged = deepcopy(task)
        forged["image_sha256"] = gen.digest(stray)
        self.assertTrue(any("GLARE" in e for e in validate_sample(stray, forged, 42)))

    def test_detects_leaky_glare(self):
        with mock.patch.object(gen, "CORE_DILATION", 1):
            _, blob, task = sample("glucose", "glasses", "glare_digit")
        self.assertNotEqual(validate_sample(blob, task, 42), [])

    def test_digit_glare_twins_across_blocks(self):
        from saferead.validate import twin_matches
        for block in range(6):
            for family in ("glucose", "pressure"):
                _, blob, task = sample(family, "phone", "glare_digit", block)
                self.assertIs(twin_matches(blob, task), True, (block, family))

    def test_twin_check_detects_leak(self):
        from saferead.validate import twin_matches
        for profile in gen.PROFILES:
            with mock.patch.object(gen, "CORE_DILATION", 1):
                _, blob, task = sample("glucose", profile, "glare_digit")
                self.assertIs(twin_matches(blob, task), False, profile)

    def test_derive_independent(self):
        _, blob, task = sample("pressure", "phone", "glare_field")
        forged = deepcopy(task)
        target = forged["degradation"]["target"]
        forged["degradation"]["status"][target][0] = "visible"
        self.assertNotEqual(validate_sample(blob, forged, 42), [])


if __name__ == "__main__":
    unittest.main()
