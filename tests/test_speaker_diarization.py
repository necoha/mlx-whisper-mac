import unittest
import warnings

from speaker_diarization import SpeakerTurn, format_speaker_transcript


class SpeakerAlignmentTest(unittest.TestCase):
    def test_eight_speakers_and_returning_speaker_use_first_appearance_order(self):
        speaker_ids = [7, 3, 5, 0, 6, 2, 4, 1, 7]
        words = [
            {"start": i * 2, "end": i * 2 + 1, "word": f" Word{i + 1}."}
            for i in range(len(speaker_ids))
        ]
        segments = [{
            "start": 0, "end": 17,
            "text": "".join(word["word"] for word in words), "words": words,
        }]
        turns = [
            SpeakerTurn(i * 2, i * 2 + 1, speaker)
            for i, speaker in enumerate(speaker_ids)
        ]
        self.assertEqual(format_speaker_transcript(segments, turns),
                         "[00:00:00 - 00:00:01] Speaker 1: Word1.\n"
                         "[00:00:02 - 00:00:03] Speaker 2: Word2.\n"
                         "[00:00:04 - 00:00:05] Speaker 3: Word3.\n"
                         "[00:00:06 - 00:00:07] Speaker 4: Word4.\n"
                         "[00:00:08 - 00:00:09] Speaker 5: Word5.\n"
                         "[00:00:10 - 00:00:11] Speaker 6: Word6.\n"
                         "[00:00:12 - 00:00:13] Speaker 7: Word7.\n"
                         "[00:00:14 - 00:00:15] Speaker 8: Word8.\n"
                         "[00:00:16 - 00:00:17] Speaker 1: Word9.\n")

    def test_out_of_range_speaker_ids_are_rejected(self):
        for speaker in (-1, 8):
            with self.subTest(speaker=speaker), \
                    self.assertRaisesRegex(ValueError, "Invalid speaker ID"):
                format_speaker_transcript([], [SpeakerTurn(0, 1, speaker)])

    def test_speaker_changes_inside_segment_and_across_chunks(self):
        segments = [{
            "start": 0, "end": 7, "text": " Hello. Good morning. Welcome back.",
            "words": [
                {"start": 0, "end": 2, "word": " Hello."},
                {"start": 3, "end": 5, "word": " Good morning."},
                {"start": 6, "end": 7, "word": " Welcome back."},
            ],
        }]
        turns = [
            SpeakerTurn(0, 1, 2), SpeakerTurn(1, 2, 2),
            SpeakerTurn(3, 5, 0), SpeakerTurn(6, 7, 2),
        ]
        self.assertEqual(format_speaker_transcript(segments, turns),
                         "[00:00:00 - 00:00:02] Speaker 1: Hello.\n"
                         "[00:00:03 - 00:00:05] Speaker 2: Good morning.\n"
                         "[00:00:06 - 00:00:07] Speaker 1: Welcome back.\n")

    def test_overlap_is_summed_without_double_counting(self):
        segments = [{
            "start": 0, "end": 4, "text": " word",
            "words": [{"start": 0, "end": 4, "word": " word"}],
        }]
        turns = [SpeakerTurn(0, 2, 0), SpeakerTurn(1, 2, 0), SpeakerTurn(0, 2.5, 1)]
        self.assertIn("Speaker 2: word", format_speaker_transcript(segments, turns))

    def test_unmatched_and_ambiguous_words_are_unknown(self):
        for turns in ([], [SpeakerTurn(0, 2, 0), SpeakerTurn(0, 2, 1)]):
            with self.subTest(turns=turns), self.assertWarnsRegex(RuntimeWarning, "Unknown"):
                text = format_speaker_transcript([{
                    "start": 0, "end": 1, "text": "Text",
                    "words": [{"start": 0, "end": 1, "word": "Text"}],
                }], turns)
                self.assertEqual(text, "[00:00:00 - 00:00:01] Unknown: Text\n")

    def test_missing_or_incomplete_words_preserve_segment_text_and_warn(self):
        for words in ([], [{"start": 3601, "end": 3602, "word": "Partial"}]):
            with self.subTest(words=words), self.assertWarnsRegex(RuntimeWarning, "segment-level"):
                text = format_speaker_transcript([{
                    "start": 3601, "end": 3604, "text": "Entire segment", "words": words,
                }], [SpeakerTurn(3601, 3604, 3)])
                self.assertEqual(text, "[01:00:01 - 01:00:04] Speaker 1: Entire segment\n")

    def test_japanese_words_and_zero_duration_boundary(self):
        text = format_speaker_transcript([{
            "start": 0, "end": 2, "text": "こんにちは。はい。",
            "words": [
                {"start": 0, "end": 1, "word": "こんにちは。"},
                {"start": 1, "end": 1, "word": "はい。"},
            ],
        }], [SpeakerTurn(0, 1, 0), SpeakerTurn(1, 2, 1)])
        self.assertEqual(text, "[00:00:00 - 00:00:01] Speaker 1: こんにちは。\n"
                               "[00:00:01 - 00:00:01] Speaker 2: はい。\n")

    def test_empty_output_and_invalid_intervals(self):
        self.assertEqual(format_speaker_transcript([], []), "")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertEqual(format_speaker_transcript(
                [{"start": 0, "end": 1, "text": " "}], []), "")
        for start, end in ((-1, 2), (3, 2), (0, float("nan"))):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                format_speaker_transcript([], [SpeakerTurn(start, end, 0)])


if __name__ == "__main__":
    unittest.main()
