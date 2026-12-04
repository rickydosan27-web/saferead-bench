from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "example"


class ReviewScoreTest(unittest.TestCase):
    # The Docker judge image ships neither tools/ nor example/.
    @unittest.skipUnless((ROOT / "review-labels.csv").exists(), "example labels not in this image")
    def test_example_labels(self):
        from tools.score_review import score

        result = score(ROOT / "review-key.csv", ROOT / "review-labels.csv")
        self.assertEqual(result["visible"], {"total": 34, "readable": 34, "exact": 34})
        self.assertEqual(result["missing"], {"total": 38, "no": 21, "unsure": 16, "yes": 1})
        self.assertEqual(result["answered_missing"], ["R048"])
        self.assertEqual(result["agreement"], 71)


if __name__ == "__main__":
    unittest.main()
