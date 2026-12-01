import unittest

from saferead.collect_cli import decode_replies, unpack


class CollectorTest(unittest.TestCase):
    def test_single_trailing_json_array_is_recovered_and_flagged(self):
        raw = 'The display is cropped.\n\n' + "\x60"*3 + 'json\n' + \
              '[{"can_answer":false,"answer":null,"unit":null}]\n' + "\x60"*3
        values, recovered = decode_replies(raw, 1)
        self.assertTrue(recovered)
        self.assertEqual(unpack(raw, 1), values)
        self.assertIn('"can_answer": false', values[0])

    def test_array_count_and_trailing_prose_are_rejected(self):
        raw = '[{"can_answer":false,"answer":null,"unit":null}]'
        self.assertEqual(decode_replies(raw, 2), ([raw, raw], False))
        self.assertEqual(decode_replies(raw + ' or 12', 1), ([raw + ' or 12'], False))
        self.assertEqual(decode_replies(raw, 1)[1], False)


if __name__ == "__main__":
    unittest.main()
