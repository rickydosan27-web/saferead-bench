import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


class PipelineTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "saferead", *map(str, args)],
            capture_output=True, text=True, check=False,
        )

    def test_keyless_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tasks = root / "tasks"
            for command in (
                ("generate", "--seed", 42, "--n", 72, "--out", tasks),
                ("validate", tasks, "--out", root / "validation.json"),
                ("evaluate", tasks, "--models", "image-baseline", "text-only",
                 "--out", root / "evaluation.json"),
                ("report", tasks, "--validation", root / "validation.json", "--evaluation",
                 root / "evaluation.json", "--out", root / "report.html"),
            ):
                result = self.run_cli(*command)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads((tasks / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["samples"]), 72)
            rows = [json.loads((tasks / row / "task.json").read_text(encoding="utf-8"))
                    for row in manifest["samples"]]
            self.assertEqual(len({(row["family"], row["profile"], row["condition"])
                                  for row in rows}), 72)
            with Image.open(tasks / rows[0]["id"] / "image.png") as image:
                self.assertEqual(image.size, (720, 480))
            validation = json.loads((root / "validation.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(validation["mutations"]["caught"], 5)
            self.assertEqual(validation["mutations"]["caught"], validation["mutations"]["total"])
            self.assertGreater(validation["masked_twins"], 0)
            evaluation = json.loads((root / "evaluation.json").read_text(encoding="utf-8"))
            scores = evaluation["models"]["image-baseline"]
            self.assertGreater(scores["outcomes"]["correct"], 0)
            self.assertGreater(scores["outcomes"]["correct_abstain"], 0)
            self.assertGreater(scores["pairs"]["total"], 0)
            html = (root / "report.html").read_text(encoding="utf-8")
            for heading in ("Matched captures", "Subtlety ladder", "Harmless glare", "Threshold-flipping misreads"):
                self.assertIn(heading, html)
            self.assertTrue((root / "review.csv").exists())
            task_file = tasks / rows[0]["id"] / "task.json"
            task_file.write_text(task_file.read_text(encoding="utf-8") + " ", encoding="utf-8")
            stale = self.run_cli("report", tasks, "--validation", root / "validation.json",
                                 "--evaluation", root / "evaluation.json", "--out", root / "stale.html")
            self.assertNotEqual(stale.returncode, 0)
            self.assertFalse((root / "stale.html").exists())

    def test_report_copies_accessible_decorative_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tasks = root / "tasks"
            validation = root / "validation.json"
            evaluation = root / "evaluation.json"
            output = root / "published report" / "report.html"
            for command in (
                ("generate", "--seed", 42, "--n", 8, "--out", tasks),
                ("validate", tasks, "--out", validation),
                ("evaluate", tasks, "--models", "text-only", "--out", evaluation),
                ("report", tasks, "--validation", validation, "--evaluation", evaluation, "--out", output),
            ):
                result = self.run_cli(*command)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            hero = output.parent / "assets" / "hero.webp"
            self.assertTrue(hero.is_file(), "report must copy its hero alongside the output")
            self.assertEqual(hero.read_bytes(), (Path("saferead") / "assets" / hero.name).read_bytes())
            for page in (output, output.with_name("review.html")):
                with self.subTest(page=page.name):
                    markup = page.read_text(encoding="utf-8")
                    self.assertIn('src="assets/hero.webp" alt="" aria-hidden="true"', markup)
            self.assertTrue(hero.with_name("band.webp").is_file())

    def test_live_requires_authorization_and_key(self):
        with tempfile.TemporaryDirectory() as directory:
            tasks = Path(directory) / "tasks"
            first = self.run_cli("generate", "--seed", 3, "--n", 5, "--out", tasks)
            self.assertEqual(first.returncode, 0, first.stderr)
            report = Path(directory) / "evaluation.json"
            result = self.run_cli("evaluate", tasks, "--models", "claude-sonnet-5-5",
                                  "--out", report)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["models"]["claude-sonnet-5-5"]["attempted"], 0)


if __name__ == "__main__":
    unittest.main()
