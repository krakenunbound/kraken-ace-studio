from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

PYTHON_ROOT = Path(__file__).resolve().parents[1]
if str(PYTHON_ROOT) not in sys.path:
    sys.path.insert(0, str(PYTHON_ROOT))

import ai_assist
import ai_guides
import ai_vault


class AiGuideTests(TestCase):
    def test_images_are_square(self):
        pack = ai_guides.pack("images")
        self.assertEqual(pack["constraints"]["aspect"], "1:1")
        self.assertIn("1:1", pack["system"])

    def test_video_orientation(self):
        wide = ai_guides.pack("video", orientation="landscape")
        tall = ai_guides.pack("video", orientation="portrait")
        self.assertEqual(wide["constraints"]["aspect"], "16:9")
        self.assertEqual(tall["constraints"]["aspect"], "9:16")
        self.assertIn("16:9", wide["system"])
        self.assertIn("9:16", tall["system"])

    def test_song_system_names_flash_inputs(self):
        system = ai_guides.song_system()
        for value in ("ACE Music v1 Flash", "caption and optional lyrics", "Title:", "[Verse 1]", "4096", "Metadata:"):
            self.assertIn(value, system)

    def test_lyric_guide_uses_arrangement_tags(self):
        system = ai_guides.lyrics_system()
        self.assertIn("[Chorus - Male and Female Duet]", system)
        self.assertIn("backing responses and ad-libs in parentheses", system)

    def test_title_response_can_be_a_single_line(self):
        result = ai_assist._parse_writing("Title: Borrowed Light")
        self.assertEqual({"title": "Borrowed Light", "lyrics": "", "description": ""}, result)

    def test_writing_request_keeps_the_idea(self):
        user = ai_assist._writing_user("generate", idea="A techno song about my dog Charlie")
        self.assertIn("techno song about my dog Charlie", user)

    def test_flash_section_cues_survive_cloud_round_trip(self):
        from unittest.mock import patch

        raw = "Title: Rain\r\n\r\nWarm folk duet.\r\nMetadata: key=Ab; bpm=72.5\r\n\r\n[Verse 1 - Male Lead, Piano]\r\n帰ろう"
        with patch.object(ai_assist, "prepare", return_value=dict(provider="", model="", key="")), patch.object(ai_assist, "_complete", return_value=raw):
            proposal = ai_assist.write("generate", idea="duet")
        self.assertEqual("Warm folk duet.", proposal["description"])
        self.assertEqual("[Verse 1 - Male Lead, Piano]\r\n帰ろう", proposal["lyrics"])
        self.assertEqual("A♭ major", proposal["keyscale"])
        self.assertEqual(72.5, proposal["bpm"])

    def test_writer_keeps_original_brief_and_lyrics_for_local_caption_fitting(self):
        from unittest.mock import patch

        raw = "Title: Rain\n\n" + "x" * 2000 + "\n\n[Verse 1]\n" + "y" * 2100
        with patch.object(ai_assist, "prepare", return_value=dict(provider="", model="", key="")), patch.object(ai_assist, "_complete", return_value=raw):
            draft = ai_assist.write("generate")
        self.assertEqual("x" * 2000, draft["description"])
        self.assertEqual("[Verse 1]\n" + "y" * 2100, draft["lyrics"])

    def test_draft_lyrics_uses_brief_language_outline_and_duration_without_replacing_metadata(self):
        from unittest.mock import patch

        raw = "Title: Provider's replacement\n\nA different caption.\n\n[Verse]\n在家里写我的歌"
        access = {"provider": "gemini", "model": "fixture", "key": "unused"}
        with patch.object(ai_assist, "prepare", return_value=access) as prepare, patch.object(ai_assist, "_complete", return_value=raw) as complete:
            draft = ai_assist.write("draft_lyrics", title="Home studio", description="Dark techno about musical freedom",
                                    lyrics="[Verse]\n[Chorus]", language="zh", duration=60)
        prepare.assert_called_once_with("writing")
        self.assertEqual(draft, {"lyrics": "[Verse]\n在家里写我的歌", "title": "", "description": ""})
        prompt = complete.call_args.args[-1]
        for expected in ("Home studio", "Dark techno about musical freedom", "[Verse]\n[Chorus]", "zh", "60 seconds"):
            self.assertIn(expected, prompt)

    def test_draft_lyrics_refuses_disabled_writing_or_authored_words_before_call(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as temp, patch.object(ai_vault, "VAULT_PATH", Path(temp) / "api-keys.json"), patch.object(ai_assist, "_complete") as complete:
            with self.assertRaises(PermissionError):
                ai_assist.write("draft_lyrics", description="My song")
            with patch.object(ai_assist, "prepare", return_value={}):
                with self.assertRaisesRegex(ValueError, "blank lyric"):
                    ai_assist.write("draft_lyrics", description="My song", lyrics="Already wrote this")
            complete.assert_not_called()

    def test_writer_reads_complete_long_brief_in_requested_historical_language(self):
        from unittest.mock import patch

        brief = "Low drum. " * 1000 + "End with a bowed lyre."
        access = {"provider": "", "model": "", "key": ""}
        with patch.object(ai_assist, "prepare", return_value=access), patch.object(ai_assist, "_complete", return_value="[Verse]\nDeyr fé") as complete:
            ai_assist.write("draft_lyrics", description=brief, language="non")
        self.assertIn(brief, complete.call_args.args[-1])
        self.assertIn("Old Norse", complete.call_args.args[-1])

    def test_draft_lyrics_rejects_unusable_response_and_reserves_selected_voice_space(self):
        from unittest.mock import patch

        access = {"provider": "", "model": "", "key": ""}
        voice = {"id": "voice", "name": "Private vocal name", "expanded": "tight and bright"}
        with patch.object(ai_assist, "prepare", return_value=access), patch.object(ai_assist, "_complete") as complete, patch.object(ai_assist.voice_profiles, "resolve_assigned", return_value={"female": voice}):
            for raw in ("", "[Verse]\n[Chorus]", "[Intro]\n…", '{"foo":"bar"}', '{"description":"[Verse]"}'):
                with self.subTest(raw=raw), self.assertRaisesRegex(RuntimeError, "no usable"):
                    complete.return_value = raw
                    ai_assist.write("draft_lyrics", description="Techno")
            complete.return_value = "x" * 4080
            with self.assertRaisesRegex(ValueError, "4,096"):
                ai_assist.write("draft_lyrics", description="Techno", voice_slots={"female": "voice"})
            prompt = complete.call_args.args[-1]
            self.assertNotIn("Private vocal name", prompt)
            self.assertIn("tight and bright", prompt)

    def test_selected_cast_reaches_each_writer_and_corrects_returned_directions(self):
        from unittest.mock import patch

        access = {"provider": "", "model": "", "key": ""}
        slots = {"female": "voice-smoky-mezzo"}
        stale = "[Verse 2 - Intimate Alto, Fingerpicked Guitar]\nI miss my alto sax"
        for action in ("generate", "optimize", "draft_lyrics"):
            response = "Title: Air\n\nA close alto sings.\n\n" + stale if action == "generate" else stale
            with self.subTest(action=action), patch.object(ai_assist, "prepare", return_value=access), patch.object(ai_assist, "_complete", return_value=response) as complete:
                result = ai_assist.write(action, description="A close alto sings.", voice_slots=slots)
                prompt = complete.call_args.args[-1].lower()
                self.assertIn("low smoky mezzo", prompt)
                self.assertNotIn("close alto sings", prompt)
                self.assertIn("[Verse 2 - Intimate low smoky mezzo, Fingerpicked Guitar]", result["lyrics"])
                self.assertIn("I miss my alto sax", result["lyrics"])

    def test_assist_refuses_when_disabled(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        with TemporaryDirectory() as temp, patch.object(ai_vault, "VAULT_PATH", Path(temp) / "api-keys.json"):
            with self.assertRaises(PermissionError):
                ai_assist.prepare("writing")

    def test_elevenlabs_key_enable_and_removal_are_independent_of_writing(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as temp, patch.object(ai_vault, "VAULT_PATH", Path(temp) / "api-keys.json"):
            key = "mock-elevenlabs-1234"
            public = ai_vault.apply_update({"providers": {"elevenlabs": {"key": key}}})
            self.assertNotIn(key, str(public))
            self.assertEqual(public["providers"]["elevenlabs"]["last4"], "1234")
            with self.assertRaises(PermissionError):
                ai_vault.require_enabled("sound_effects")
            ai_vault.apply_update({"capabilities": {"sound_effects": {"enabled": True}}})
            self.assertEqual(ai_vault.require_enabled("sound_effects")["key"], key)
            self.assertFalse(ai_vault.status()["writing"]["configured"])
            ai_vault.apply_update({"providers": {"elevenlabs": {"clear": True}}})
            self.assertFalse(ai_vault.status()["sound_effects"]["enabled"])

    def test_writing_uses_the_selected_providers_key_and_model(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as temp, patch.object(ai_vault, "VAULT_PATH", Path(temp) / "api-keys.json"):
            ai_vault.apply_update({"providers": {"openai": {"key": "test-only"}}})
            self.assertFalse(ai_vault.status()["writing"]["configured"])
            ai_vault.apply_update({"capabilities": {"writing": {"provider": "openai", "model": "", "enabled": True}}})
            access = ai_vault.require_enabled("writing")
            self.assertEqual(access["model"], "")
            self.assertEqual(access["provider"], "openai")
            self.assertTrue(ai_vault.status()["writing"]["configured"])

    def test_parse_json_fenced_block(self):
        parsed = ai_assist._parse_writing('```json\n{"lyrics":"[Verse]\\nHello","title":"Hello"}\n```')
        self.assertEqual("[Verse]\nHello", parsed["lyrics"])
        self.assertEqual("Hello", parsed["title"])

    def test_parse_plain_lyrics_and_reject_brace(self):
        parsed = ai_assist._parse_writing("Title: Event Horizon\n\n[Verse]\nI fall through the dark")
        self.assertEqual("Event Horizon", parsed["title"])
        self.assertIn("[Verse]", parsed["lyrics"])
        self.assertTrue(ai_assist._looks_like_json_junk("{"))
        self.assertFalse(ai_assist._looks_like_json_junk("[Verse]\nhello"))

    def test_parse_full_song_package(self):
        raw = (
            "Title: Charlie in the Grid\n\n"
            "Global Metadata\nBasic Attributes: 132 BPM techno.\n\n"
            "Vocal Details\nSinger A.\n\n"
            "Arrangement\nFour-on-the-floor kick.\n\n"
            "[Verse]\nCharlie runs the midnight floor"
        )
        parsed = ai_assist._parse_writing(raw)
        self.assertEqual("Charlie in the Grid", parsed["title"])
        self.assertIn("132 BPM techno", parsed["description"])
        self.assertIn("[Verse]", parsed["lyrics"])
        self.assertNotIn("Global Metadata", parsed["lyrics"])

    def test_split_caption_out_of_lyrics(self):
        raw = "Global Metadata\nBasic Attributes: space rock.\n\nVocal Details\nSinger A.\n\nArrangement\nSparse drums.\n\n[Intro]\n\n[Verse]\nThe stars begin to stretch"
        parsed = ai_assist._parse_writing(raw)
        self.assertIn("[Verse]", parsed["lyrics"])
        self.assertNotIn("Global Metadata", parsed["lyrics"])
        self.assertIn("Global Metadata", parsed["description"])
        self.assertIn("space rock", parsed["description"])

    def test_parse_broken_gemini_json_blob(self):
        raw = (
            '  "title": "Singularity",\n'
            '  "lyrics": "[Intro]\\n\\n[Verse]\\nThe stars begin to stretch and fade\\n'
            'A silent curve that we have made\\n[Chorus]\\nFalling deep into the gravity\\n'
            'Singularity\\nSet me free"\n'
            "}\n}"
        )
        parsed = ai_assist._parse_writing(raw)
        self.assertEqual("Singularity", parsed["title"])
        self.assertIn("[Intro]", parsed["lyrics"])
        self.assertIn("Falling deep into the gravity", parsed["lyrics"])
        self.assertNotIn('"lyrics"', parsed["lyrics"])
        self.assertFalse(ai_assist._looks_like_json_junk(parsed["lyrics"]))
