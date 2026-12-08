import unittest

from transcript_timestamps import (
    format_timestamp,
    format_timestamped_transcript,
    simplify_segments,
)


class TranscriptTimestampsTest(unittest.TestCase):
    def test_format_timestamp_uses_hours_and_discards_fractions(self):
        self.assertEqual(format_timestamp(4.99), "00:00:04")
        self.assertEqual(format_timestamp(3661.9), "01:01:01")

    def test_simplify_segments_strips_text_and_skips_empty_segments(self):
        segments = [
            {"start": 0, "end": 2.5, "text": " Hello ", "tokens": [1, 2]},
            {"start": 2.5, "end": 3.0, "text": "   "},
            {"start": 3.0, "end": 4.0, "text": ""},
        ]

        self.assertEqual(simplify_segments(segments), [(0.0, 2.5, "Hello")])

    def test_format_timestamped_transcript(self):
        transcript = format_timestamped_transcript([
            (0.0, 4.2, "First segment"),
            (3600.0, 3605.0, "Second segment"),
        ])

        self.assertEqual(
            transcript,
            "[00:00:00 - 00:00:04] First segment\n"
            "[01:00:00 - 01:00:05] Second segment\n",
        )
        self.assertEqual(format_timestamped_transcript([]), "")


if __name__ == "__main__":
    unittest.main()
