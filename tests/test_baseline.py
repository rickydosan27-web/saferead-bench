import unittest

from saferead.baseline import vision
from saferead.evaluate import grade
from saferead.generate import FAMILIES, PROFILES, make_sample


def first_outcome(family, profile, condition):
    image, task = make_sample(42, 0, family, profile, condition)
    question = task["questions"][0]
    reply = vision(image, [q["prompt"] for q in task["questions"]])[0]
    return grade(reply, question["reference"])


class BaselineTest(unittest.TestCase):
    def test_reads_clean_all_profiles(self):
        outcomes = [first_outcome(f, p, "clean") for f in FAMILIES for p in PROFILES]
        self.assertGreaterEqual(outcomes.count("correct"), 7, outcomes)

    def test_abstains_on_digit_glare(self):
        self.assertEqual(first_outcome("glucose", "phone", "glare_digit"), "correct_abstain")

    def test_answers_through_decoy_glare(self):
        self.assertEqual(first_outcome("glucose", "phone", "glare_decoy"), "correct")


if __name__ == "__main__":
    unittest.main()
