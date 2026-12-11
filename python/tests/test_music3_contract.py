from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flash_engine
import flash_runtime
import cover_art


class Music3ContractTests(unittest.TestCase):
    def test_flash_session_sends_native_plan_overrides_and_score(self):
        request = {
            "generation_description": "Muted trumpet over brushed drums",
            "rendered_lyrics": "", "score": "X:1\nK:C\nCDEF|",
            "abc": False, "duration": 12, "auto_duration": False, "bpm": 96,
            "timesignature": 4, "keyscale": "C major", "seed": 0,
        }
        payload = flash_engine.session_payload(request)
        self.assertTrue(payload["abc"])
        self.assertTrue(payload["streaming"])
        self.assertEqual(payload["caption"], request["generation_description"])
        for field in ("duration", "score", "bpm", "timesignature", "keyscale", "seed"):
            self.assertEqual(request[field], payload[field])

    def test_automatic_generation_leaves_plan_settings_to_flash(self):
        payload = flash_engine.session_payload({
            "generation_description": "Solo piano instrumental", "rendered_lyrics": "",
            "duration": 120, "auto_duration": True, "abc": False,
        })
        self.assertEqual({"caption", "lyrics", "abc", "streaming"}, set(payload))
        self.assertFalse(payload["abc"])

    def test_cover_renderer_has_anatomy_guard_and_step_progress(self):
        root = Path(__file__).resolve().parents[1]
        renderer = (root / "cover_art_renderer.py").read_text(encoding="utf-8")
        bridge = (root / "cover_art.py").read_text(encoding="utf-8")
        self.assertIn("extra limbs", renderer)
        self.assertIn("COVER_PROGRESS", renderer)
        self.assertIn("progress_base + progress_span", bridge)

    def test_stem_runner_uses_parseable_progress_and_local_model(self):
        root = Path(__file__).resolve().parents[1]
        runner = (root / "demucs_runner.py").read_text(encoding="utf-8")
        studio = (root / "main.py").read_text(encoding="utf-8")
        self.assertIn("STEM_PROGRESS", runner)
        self.assertIn('STEMS_ROOT', studio)
        self.assertIn('"--repo", str(STEMS_ROOT)', studio)

    def test_player_does_not_reroute_native_audio_through_web_audio(self):
        app = (Path(__file__).resolve().parents[2] / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("captureStream", app)
        self.assertNotIn("createMediaElementSource", app)
        self.assertIn("Stop and return to 0:00", app)
        self.assertIn("element.currentTime = 0", app)

    def test_song_studio_uses_existing_stems_instead_of_an_audiomass_iframe(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        studio = (root / "src" / "SongStudio.tsx").read_text(encoding="utf-8")
        self.assertIn("<SongStudio", app)
        self.assertIn('extractStems(songFolderName(song), "6")', app)
        self.assertNotIn('<iframe title={`Audio Editor', app)
        for feature in ("Original mix", "Mute", "solo", "Export custom mix", "Instrumental", "Acapella"):
            self.assertIn(feature.casefold(), studio.casefold())

    def test_studio_spectrum_stays_in_app_without_popup(self):
        studio = (Path(__file__).resolve().parents[2] / "src" / "SongStudio.tsx").read_text(encoding="utf-8")
        self.assertIn("function Spectrum", studio)
        self.assertIn("captureStream", studio)
        self.assertIn("stream.getAudioTracks().length === 0", studio)
        self.assertIn('audio.addEventListener("playing", connect)', studio)
        self.assertNotIn("window.open", studio)

    def test_studio_failure_is_contained_instead_of_blanking_the_application(self):
        studio = (Path(__file__).resolve().parents[2] / "src" / "SongStudio.tsx").read_text(encoding="utf-8")
        self.assertIn("class StudioCrashBoundary", studio)
        self.assertIn("static getDerivedStateFromError", studio)
        self.assertIn("Studio could not open", studio)
        self.assertIn("<StudioCrashBoundary", studio)

    def test_studio_exposes_local_multitrack_editing_without_a_track_cap(self):
        root = Path(__file__).resolve().parents[2]
        studio = (root / "src" / "SongStudio.tsx").read_text(encoding="utf-8")
        api = (root / "src" / "api.ts").read_text(encoding="utf-8")
        backend = (root / "python" / "main.py").read_text(encoding="utf-8")
        for feature in ("Add track", "Fade in", "Fade out", "Trim song", "Mute range", "Export range", "Undo", "Redo", "This Lane", "All lanes", "Echo", "Reverb", "Auto-pan", "Low-pass", "High-pass", "Telephone", "Saturation", "Tremolo", "Stereo widen", "Limiter", "Auto level", "Normalize", "Louder", "Quieter", "Razor", "Insert space", "EFFECTS & SOUNDS", "From your library", "Start of song", "Start of clip or range", "L/R split", "studio-ruler", "studio-timeline-playhead", "No fades", "Swap L ↔ R"):
            self.assertIn(feature, studio)
        self.assertIn("offset: position", studio)
        self.assertIn('max={Math.max(.01, mixEnd)}', studio)
        self.assertIn("const silenceAudio", studio)
        self.assertIn("peak * gain", studio)
        self.assertIn('gain={clipGain(clip)}', studio)
        self.assertIn("blockTop: bounds.top", studio)
        self.assertIn("key={activeEditorSong.id}", (root / "src" / "App.tsx").read_text(encoding="utf-8"))
        effects_page = (root / "src" / "EffectsPage.tsx").read_text(encoding="utf-8")
        self.assertIn("Open Studio", effects_page)
        self.assertIn("importStudioTrack", api)
        self.assertIn("studio/import", backend)
        self.assertIn("tracks: list[StudioTrackState] = Field(default_factory=list)", backend)
        self.assertNotIn("tracks: list[StudioTrackState] = Field(default_factory=list, max_length", backend)

    def test_library_cards_reserve_full_left_edge_for_larger_art(self):
        css = (Path(__file__).resolve().parents[2] / "src" / "App.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns:132px minmax(0,1fr) 42px", css)
        self.assertIn("grid-row:1/3", css)
        self.assertIn("grid-column:2/4", css)

    def test_library_stem_branch_exposes_stems_and_moves_them_to_studio(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        css = (root / "src" / "App.css").read_text(encoding="utf-8")
        self.assertIn('title="Stems"', app)
        self.assertIn('className="stem-tree-icon"', app)
        self.assertIn("Move stems to Studio", app)
        self.assertIn("void openAudioEditor(song)", app)
        self.assertIn(".stem-branch-panel{", css)

    def test_karaoke_player_uses_continuous_timing_and_one_lyric_layer(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        karaoke = (root / "src" / "KaraokeLyrics.tsx").read_text(encoding="utf-8")
        css = (root / "src" / "App.css").read_text(encoding="utf-8")
        self.assertIn("function KaraokeLyrics", karaoke)
        self.assertIn("requestAnimationFrame", app)
        self.assertIn('className="karaoke-track"', karaoke)
        self.assertIn('className="karaoke-translation"', karaoke)
        self.assertEqual(1, css.count(".karaoke-track{"))

    def test_karaoke_panel_has_a_persistent_collapse_toggle(self):
        app = (Path(__file__).resolve().parents[2] / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn('className={`transport-lyrics', app)
        self.assertIn('localStorage.setItem("music3-lyrics-visible"', app)
        self.assertIn('lyricsVisible && <KaraokeLyrics', app)
        self.assertIn('aria-pressed={lyricsVisible && hasTimedLyrics}', app)

    def test_karaoke_does_not_highlight_upcoming_lines_during_instrumental_gaps(self):
        app = (Path(__file__).resolve().parents[2] / "src" / "KaraokeLyrics.tsx").read_text(encoding="utf-8")
        self.assertIn("const performingIndex = lines.findIndex", app)
        self.assertIn("let focusIndex = performingIndex", app)
        self.assertIn('index === performingIndex ? "active"', app)
        self.assertNotIn('index === activeIndex ? "active"', app)

    def test_lyrics_sync_is_local_and_optional(self):
        root = Path(__file__).resolve().parents[2]
        setup = (root / "Setup Lyrics Sync.bat").read_text(encoding="utf-8")
        bridge = (root / "python" / "lyrics_sync.py").read_text(encoding="utf-8")
        self.assertIn("whisperx==3.8.6", setup)
        self.assertIn('ROOT / "models" / "lyrics"', bridge)
        self.assertIn('"HF_HOME"', bridge)
        self.assertNotIn("http://127.0.0.1", bridge)

    def test_prompt_presets_wrap_without_an_overlapping_scrollbar(self):
        css = (Path(__file__).resolve().parents[2] / "src" / "App.css").read_text(encoding="utf-8")
        helper_rule = css.split(".helper-presets{", 1)[1].split("}", 1)[0]
        self.assertIn("flex-wrap:wrap", helper_rule)
        self.assertIn("overflow:visible", helper_rule)
        self.assertNotIn("overflow-x:auto", helper_rule)

    def test_memory_button_color_reflects_loaded_state(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        css = (root / "src" / "App.css").read_text(encoding="utf-8")
        self.assertIn('status?.service.worker_loaded ? "memory-loaded" : "memory-empty"', app)
        self.assertIn(".memory-loaded{border-color:#ff5470", css)
        self.assertIn(".memory-empty,.memory-empty:disabled{border-color:#54e0a0", css)

    def test_cover_model_has_one_canonical_local_path(self):
        self.assertEqual("juggernaut_aftermath.safetensors", cover_art.MODEL.name)
        self.assertEqual("cover_art", cover_art.MODEL.parent.name)
        self.assertEqual("models", cover_art.MODEL.parent.parent.name)
        self.assertNotIn("Kraken_Audio", str(cover_art.MODEL))

    def test_flash_model_status_requires_recurrent_weights_and_tokenizers(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(flash_runtime, "FLASH_MODELS", Path(folder)):
            root = Path(folder)
            for name in ("lm/model.safetensors", "dit/weights.safetensors", "decoder/weights.safetensors",
                         "decoder/config.json"):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"x")
            status = flash_engine.model_status(flash_runtime.flash_model_status())
            self.assertFalse(status["ready"])
            self.assertEqual(status["present"], 1)
            self.assertEqual(set(status["missing"]), {"lm", "dit"})

    def test_runtime_is_explicitly_standalone(self):
        self.assertTrue(flash_engine.runtime_status()["standalone"])

    def test_reuse_as_new_song_requests_a_random_seed(self):
        app = (Path(__file__).resolve().parents[2] / "src" / "App.tsx").read_text(encoding="utf-8")
        reuse = app.split("function reuseSong", 1)[1].split("async function saveSongDetails", 1)[0]
        self.assertIn('setLockedSeed("")', reuse)
        self.assertNotIn("setLockedSeed(String(song.seed))", reuse)

    def test_sidecar_spawn_errors_have_a_persistent_diagnostic_command(self):
        host = (Path(__file__).resolve().parents[2] / "src-tauri" / "src" / "lib.rs").read_text(encoding="utf-8")
        self.assertIn("fn sidecar_error", host)
        self.assertIn('handle.emit("sidecar-error"', host)

    def test_legacy_slider_values_do_not_leak_into_flash_payload(self):
        payload = flash_engine.session_payload({
            "generation_description": "Funk bass", "rendered_lyrics": "",
            "steps": 60, "cfg": 11, "tiled_decode": True, "exclude_styles": "jazz",
        })
        self.assertFalse({"steps", "cfg", "cfg_scale", "tiled_decode", "exclude_styles"} & payload.keys())

    def test_more_options_uses_a_real_control_icon_and_animated_chevron(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        css = (root / "src" / "App.css").read_text(encoding="utf-8")
        self.assertIn('className="options-sliders"', app)
        self.assertIn('className="options-chevron"', app)
        self.assertIn('aria-expanded={moreOptions}', app)
        self.assertNotIn('{moreOptions ? "⌃" : "⌄"}', app)
        self.assertIn(".more-options-button.open .options-chevron", css)

    def test_create_progress_follows_actions_and_translation_does_not_overflow(self):
        root = Path(__file__).resolve().parents[2]
        app = (root / "src" / "App.tsx").read_text(encoding="utf-8")
        css = (root / "src" / "App.css").read_text(encoding="utf-8")
        create_section = app.split('className={`composer main-view', 1)[1].split('className={`library-pane', 1)[0]
        self.assertLess(create_section.index("create-grid"), create_section.index("create-footer"))
        self.assertLess(create_section.index("create-action-row"), create_section.index("create-job-banner"))
        self.assertLess(create_section.index("create-job-banner"), create_section.index("<FlashPreview"))
        self.assertNotIn("position:sticky", css.split(".create-footer{", 1)[1].split("}", 1)[0])
        self.assertIn(".translation-grid textarea{height:auto;min-height:110px}", css)
        self.assertNotIn(".create-lyrics label,.create-lyrics textarea{height:100%}", css)

    def test_job_timing_shows_elapsed_beside_remaining_prediction(self):
        app = (Path(__file__).resolve().parents[2] / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("function elapsedLabel(job: Job)", app)
        self.assertIn("function remainingLabel(job: Job)", app)
        self.assertIn("timingLabel(generationJob)", app)
        self.assertIn("to render planned length", app)
        self.assertNotIn("Calculating ETA", app)
        self.assertIn("<span>elapsed</span><b>{elapsedLabel(displayJob)}</b>", app)
        self.assertIn("<span>remaining</span><b>{remainingLabel(displayJob)", app)

    def test_setup_contract_includes_private_ffmpeg_and_correct_model_layout(self):
        root = Path(__file__).resolve().parents[2]
        requirements = (root / "python" / "requirements.txt").read_text(encoding="utf-8")
        downloader = (root / "python" / "download_models.py").read_text(encoding="utf-8")
        self.assertIn("imageio-ffmpeg", requirements)
        self.assertIn('"download", "--models"', downloader)
        self.assertIn("flash_env()", downloader)


if __name__ == "__main__":
    unittest.main()
