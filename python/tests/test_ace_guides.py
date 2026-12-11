"""ACE Music v1 Flash writing and request-budget regressions."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

PYTHON_ROOT = Path(__file__).resolve().parents[1]
if str(PYTHON_ROOT) not in sys.path:
    sys.path.insert(0, str(PYTHON_ROOT))

import ai_guides


class AceCaptionContractTests(TestCase):
    def test_shared_limit_matches_flash_options(self):
        constraints = ai_guides.pack("song")["constraints"]
        self.assertEqual(4096, constraints["combined_max_chars"])
        self.assertEqual("ace-music-v1-flash", constraints["engine"])

    def test_writing_packs_are_distinct(self):
        caption = ai_guides.pack("caption")["system"]
        lyrics = ai_guides.pack("lyrics")["system"]
        song = ai_guides.pack("song")["system"]
        self.assertNotEqual(caption, lyrics)
        self.assertNotEqual(caption, song)
        self.assertIn("Draft only lyrics", lyrics)
        self.assertIn("comma-separated tags", caption)

    def test_metadata_line_is_parsed_into_engine_fields(self):
        found = ai_guides.parse_metadata(
            "A driving dark techno cut.\n"
            "Metadata: bpm=142; keyscale=F Minor; timesignature=4\n"
        )
        self.assertEqual({"bpm": 142, "keyscale": "F minor", "timesignature": "4"}, found)

    def test_nonsense_metadata_is_dropped_rather_than_passed_on(self):
        """A bad value is worse than no value: an omission is filled by the planner."""
        self.assertEqual({}, ai_guides.parse_metadata(
            "Metadata: bpm=9000; keyscale=bad key; timesignature=unknown"))
        self.assertEqual({}, ai_guides.parse_metadata("no metadata line here"))
        self.assertEqual({"bpm": 90}, ai_guides.parse_metadata(
            "Metadata: bpm=90; keyscale=; timesignature=unknown"))

    def test_metadata_never_leaks_into_caption_or_lyrics(self):
        raw = "A warm acoustic ballad.\nMetadata: bpm=72; keyscale=C Major\n\n[Verse]\nwords"
        stripped = ai_guides.strip_metadata(raw)
        self.assertNotIn("Metadata:", stripped)
        self.assertIn("[Verse]", stripped)
        self.assertIn("A warm acoustic ballad.", stripped)

    def test_metre_accidentals_and_fractional_tempo(self):
        self.assertEqual({"timesignature": "7", "keyscale": "B♭ major", "bpm": 84.5},
                         ai_guides.parse_metadata("Metadata: timesignature=7/8; key=Bb; bpm=84.5"))
        self.assertEqual({}, ai_guides.parse_metadata("Metadata: bpm=1400; key=wrong mode"))
