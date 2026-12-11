import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lyrics_align_worker as worker


class LyricTimingTests(TestCase):
    def test_unheard_lines_do_not_fill_intro_break_or_outro(self):
        lines = worker.extract_lyric_lines(
            "Unheard opening\nLight through glass\nAbsent bridge\nCall me home\nUnheard ending", "en"
        )
        words = [worker.TimedToken(word, t, t + .4) for word, t in [
            ("light", 18), ("through", 18.7), ("glass", 20), ("call", 65), ("me", 65.4), ("home", 66),
        ]]
        timed = worker.align_lyric_lines(lines, words, 90, "en")
        self.assertEqual([(line["index"], line["start"], line["end"]) for line in timed],
                         [(2, 18, 20.4), (4, 65, 66.4)])
        self.assertEqual([word["start"] for word in timed[0]["words"]], [18, 18.7, 20])
        self.assertIn("[00:18.00]Light through glass", worker.build_lrc(timed))
        self.assertIn(r"{\k30}", worker.build_ass("Title", timed))
        self.assertEqual(worker.align_lyric_lines(lines, [], 90, "en"), [])

    def test_partial_line_retains_measured_bounds_and_original_lyric(self):
        line = worker.extract_lyric_lines("golden sky above the harbor", "en")
        words = [worker.TimedToken(word, t, t + .4) for word, t in
                 [("golden", 13), ("sky", 13.8), ("harbor", 17)]]
        timed = worker.align_lyric_lines(line, words, 30, "en")
        self.assertEqual((timed[0]["text"], timed[0]["start"], timed[0]["end"], timed[0]["words"]),
                         ("golden sky above the harbor", 13, 17.4, []))

    def test_transcript_uses_word_onset_inside_a_broad_segment(self):
        result = worker.transcript_lines({"segments": [
            {"text": "first words", "start": 0, "end": 25, "words": [
                {"word": "first", "start": 16.4, "end": 17},
                {"word": "words", "start": 18, "end": 19.4}]},
            {"text": "untimed words", "start": 30, "end": 33, "words": []},
        ]})
        self.assertEqual([(line["start"], line["end"]) for line in result], [(16.4, 19.4)])

    def test_recognizer_keeps_full_recording_and_sung_word_timestamps(self):
        model = Mock()
        model.transcribe.return_value = (iter([]), SimpleNamespace(language="en", duration=90))
        with patch.dict(sys.modules, faster_whisper=SimpleNamespace(WhisperModel=lambda *a, **kw: model)):
            worker.transcribe_with_faster_whisper(Path("mix.wav"), "auto", "cpu", "test", "")
        args = model.transcribe.call_args.kwargs
        self.assertFalse(args["vad_filter"])
        self.assertEqual(args["max_initial_timestamp"], 30)
        self.assertFalse(args["condition_on_previous_text"])
        self.assertTrue(args["word_timestamps"])
        self.assertIsNone(args["language"])
