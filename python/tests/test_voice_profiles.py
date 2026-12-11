from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice_profiles


class VoiceProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "voice-profiles.json"
        self.patcher = patch.object(voice_profiles, "VOICES_PATH", self.path)
        self.patcher.start()

    def tearDown(self) -> None:
        self.patcher.stop()
        self.temp.cleanup()

    def test_seeds_built_in_profiles(self) -> None:
        names = {item["name"] for item in voice_profiles.list_profiles()}
        self.assertIn("Clear alto", names)
        self.assertIn("Ground baritone", names)
        self.assertIn("Warm backing stack", names)

    def test_private_name_never_enters_compiled_block(self) -> None:
        profile = voice_profiles.upsert({
            "name": "Stevie",
            "role": "female",
            "expanded": "Stevie is a bright alto with close diction",
            "delivery": "melodic",
        })
        compiled = voice_profiles.compile_for_generation(
            "Country", {"female": profile["id"]}, "[Verse 1]\n[Female]\nOnly her",
        )
        self.assertNotIn("Stevie", compiled["description"])
        self.assertIn("a bright alto", compiled["description"])
        self.assertEqual("[Verse 1 - Female lead]\nOnly her", compiled["rendered_lyrics"])

    def test_cast_overrides_stale_directions_in_preview_and_flash(self):
        import main

        slots = {"female": "voice-smoky-mezzo"}
        caption = "A close alto sings over alto sax and tenor guitar."
        outline = "[Verse 2 - Intimate Alto, Fingerpicked Guitar]"
        preview = main.compile_voices(main.VoiceCompileRequest(description=caption, slots=slots, lyrics=outline))
        self.assertIn("low smoky mezzo", preview["description"])
        self.assertNotIn("close alto sings", preview["description"])
        self.assertIn("alto sax and tenor guitar", preview["description"])
        self.assertIn("low smoky mezzo", preview["rendered_lyrics"])
        lyrics = outline + "\nThe alto in my story sings"
        prepared = main.prepare_generation_params({"description": caption, "lyrics": lyrics, "voice_slots": slots, "instrumental": False})
        self.assertEqual(preview["description"], prepared["generation_description"])
        self.assertEqual(preview["section_lyrics"] + "\nThe alto in my story sings", prepared["rendered_lyrics"])

    def test_legacy_duet_markers_become_tag_cues(self):
        source = "[Female]\n[Verse 1 - Piano]\nHello\n[Male]\nGoodbye\n[Duet]\n[Chorus]\nTogether"
        compiled = voice_profiles.compile_for_generation("Folk.", {
            "female": "voice-clear-alto", "male": "voice-ground-baritone",
        }, source)
        self.assertEqual(
            "[Verse 1 - Piano, Female lead]\nHello\n[Verse 1 - Piano, Male lead]\nGoodbye\n[Chorus - Duet]\nTogether",
            compiled["rendered_lyrics"],
        )
        self.assertIn("Male vocal", compiled["preview"])
        self.assertEqual(2, len(compiled["snapshots"]))

    def test_tag_only_lyrics_skip_vocal_profiles(self):
        compiled = voice_profiles.compile_for_generation("Solo piano", {"female": "voice-clear-alto"}, "[Intro]\n[Outro]")
        self.assertFalse(compiled["applied"])
        self.assertEqual("Solo piano", compiled["description"])
        self.assertEqual([], compiled["snapshots"])

    def test_snapshot_takes_precedence_and_caption_survives(self):
        caption = "Strings and drums. " * 40
        compiled = voice_profiles.compile_for_generation(caption, {"male": "voice-ground-baritone"}, "Words",
            [{"id": "voice-ground-baritone", "name": "Old voice", "expanded": "airy tenor"}])
        self.assertTrue(compiled["preview"].startswith(caption))
        self.assertIn("airy tenor", compiled["preview"])

    def test_apply_replaces_vocal_details_only(self) -> None:
        description = (
            "Global Metadata\nBasic Attributes: folk.\n\n"
            "Vocal Details\nVocal Gender & Timbre: leftover template singer.\n\n"
            "Arrangement\nInstrument Lifecycle: lyre."
        )
        result = voice_profiles.apply_vocal_block(description, "Female vocal: a clear alto.")
        self.assertIn("folk. lyre.", result)
        self.assertNotIn("Global Metadata", result)
        self.assertIn("Female vocal: a clear alto.", result)
        self.assertNotIn("leftover template singer", result)

    def test_compile_for_generation_is_noop_without_slots(self) -> None:
        result = voice_profiles.compile_for_generation("plain description", {})
        self.assertFalse(result["applied"])
        self.assertEqual("plain description", result["description"])

    def test_duplicate_is_not_built_in(self) -> None:
        copy = voice_profiles.duplicate("voice-clear-alto")
        self.assertFalse(copy["built_in"])
        self.assertTrue(copy["name"].endswith("copy"))
        self.assertNotEqual("voice-clear-alto", copy["id"])

    def test_prepare_generation_compiles_slots_without_rewriting_saved_description(self) -> None:
        import main
        params = {
            "title": "Test",
            "description": "Global Metadata\nBasic Attributes: folk.\n\nVocal Details\nVocal Gender & Timbre: leftover.\n\nArrangement\nInstrument Lifecycle: lyre.",
            "lyrics": "[Verse]\nHello\n[Female]\nOnly her",
            "instrumental": False,
            "voice_slots": {"female": "voice-clear-alto", "male": "", "backing": ""},
        }
        prepared = main.prepare_generation_params(params)
        self.assertEqual(params["description"], prepared["description"])
        self.assertIn("Female vocal", prepared["generation_description"])
        self.assertNotIn("leftover", prepared["generation_description"])
        self.assertEqual("voice-clear-alto", prepared["voice_slots"]["female"])
        self.assertTrue(prepared["voice_snapshots"])


if __name__ == "__main__":
    unittest.main()
