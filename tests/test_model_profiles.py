import unittest
from unittest.mock import MagicMock, patch

from app import config
from app.session import MicrophoneSession


class ModelProfileTests(unittest.TestCase):
    def test_comparison_candidates_use_the_buffered_path_without_vosk_assist(self):
        self.assertEqual(config.DEFAULT_LIVE_MODEL_PROFILE, config.WHISPER_TINY_PROFILE)
        self.assertNotIn(config.WHISPER_TINY_AUG_PROFILE, config.RELEASE_MODEL_PROFILES)
        candidates = (
            (config.WHISPER_FINAL_PROFILE, "LiveWhisper"),
            (config.WHISPER_BASE_PRETRAINED_PROFILE, "LiveWhisper"),
            (config.WHISPER_TINY_PROFILE, "LiveWhisper"),
            (config.WHISPER_TINY_PRETRAINED_PROFILE, "LiveWhisper"),
            (config.WAV2VEC2_PROFILE, "LiveWav2Vec2"),
            (config.WAV2VEC2_PRETRAINED_PROFILE, "LiveWav2Vec2"),
        )
        for profile, loader in candidates:
            with self.subTest(profile=profile):
                session = MicrophoneSession()
                model_dir = config.PROJECT_ROOT / "models" / config.LIVE_MODEL_PROFILES[profile]["name"]
                stream = MagicMock()
                stream.__enter__.side_effect = session.stop
                with patch(f"app.session.{loader}") as load, \
                     patch("app.session.UtteranceRecognizer") as recognizer, \
                     patch("app.session.CommandRecognizer") as assist, \
                     patch("sounddevice.check_input_settings"), \
                     patch("sounddevice.RawInputStream", return_value=stream):
                    session._run(None, profile, model_dir, command_assist=True)
                load.assert_called_once_with(model_dir)
                recognizer.assert_called_once_with(load.return_value)
                assist.assert_not_called()

    def test_buffered_partial_is_emitted_but_not_actionable(self):
        session = MicrophoneSession()
        recognizer = MagicMock()
        recognizer.feed.return_value = {"kind": "partial", "changed": True, "text": "next",
                                       "words": [], "decode_ms": 120.0}
        stream = MagicMock()

        def make_stream(**kwargs):
            def enter():
                for _ in range(2):
                    kwargs["callback"](b"\0\0" * 400, 400, None, False)
                return stream
            stream.__enter__.side_effect = enter
            return stream

        profile = config.WHISPER_TINY_PROFILE
        partial = recognizer.feed.return_value
        replies = iter([partial, None])

        def feed(pcm):
            reply = next(replies)
            if reply is None:
                session.stop()  # second block ends the session
            return reply

        recognizer.feed.side_effect = feed
        with patch("app.session.LiveWhisper"), \
             patch("app.session.UtteranceRecognizer", return_value=recognizer), \
             patch("sounddevice.check_input_settings"), \
             patch("sounddevice.RawInputStream", side_effect=make_stream):
            session._run(None, profile, config.PROJECT_ROOT / "models" / "x", command_mode="direct")
        events = []
        while not session.events.empty():
            events.append(session.events.get_nowait())
        partials = [event for event in events if event["kind"] == "partial"]
        self.assertEqual(len(partials), 1, events)
        self.assertFalse(partials[0]["allow_action"])

    def test_slow_decode_never_emits_an_actionable_final(self):
        session = MicrophoneSession()
        recognizer = MagicMock()
        recognizer.feed.return_value = {"kind": "final", "changed": True,
                                       "text": "hey slides next slide"}
        stream = MagicMock()

        def make_stream(**kwargs):
            stream.__enter__.side_effect = lambda: kwargs["callback"](b"\0\0" * 400, 400, None, False)
            return stream

        with patch("app.session.load_model", return_value=object()), \
             patch("app.session.StreamingRecognizer", return_value=recognizer), \
             patch("sounddevice.check_input_settings"), \
             patch("sounddevice.RawInputStream", side_effect=make_stream), \
             patch("app.session.time.perf_counter", side_effect=[0.0, 0.0, 1.0]):
            session._run(None, "light", config.model_path("light"), command_assist=False)
        events = []
        while not session.events.empty():
            events.append(session.events.get_nowait())
        self.assertTrue(any(event["kind"] == "error" and "stale-audio" in event["text"] for event in events))
        self.assertFalse(any(event["kind"] == "final" for event in events))

    def test_release_default_falls_back_to_an_installed_model(self):
        import tempfile
        from pathlib import Path

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(config, "PROJECT_ROOT", root):
            self.assertEqual(config.installed_release_profile(), config.DEFAULT_LIVE_MODEL_PROFILE)
            other = config.live_model_dir(config.WAV2VEC2_PROFILE)
            other.mkdir(parents=True)
            (other / "model.safetensors").write_bytes(b"x")
            self.assertEqual(config.installed_release_profile(), config.WAV2VEC2_PROFILE)
            default = config.live_model_dir(config.DEFAULT_LIVE_MODEL_PROFILE)
            default.mkdir(parents=True)
            (default / "model.safetensors").write_bytes(b"x")
            self.assertEqual(config.installed_release_profile(), config.DEFAULT_LIVE_MODEL_PROFILE)

    def test_profile_paths_are_fixed_project_models(self):
        self.assertEqual(config.model_path("light").name, "vosk-model-small-en-us-0.15")
        self.assertEqual(config.model_path("balanced").name, "vosk-model-en-us-0.22-lgraph")
        with self.assertRaises(ValueError):
            config.model_path("../../outside")

    def test_worker_reuses_same_profile_and_reloads_on_change(self):
        session = MicrophoneSession()
        stream = MagicMock()
        stream.__enter__.side_effect = lambda: session.stop()
        recognizer = MagicMock()
        recognizer.finish.return_value = {"text": ""}
        with patch("app.session.load_model", side_effect=[object(), object(), object()]) as load, \
             patch("app.session.StreamingRecognizer", return_value=recognizer), \
             patch("sounddevice.check_input_settings"), \
             patch("sounddevice.RawInputStream", return_value=stream):
            for profile, endpoint in (("light", 0.3), ("light", 0.3), ("balanced", 0.3), ("balanced", 0.5)):
                session._stop.clear()
                session._run(None, profile, config.model_path(profile), command_assist=False,
                             endpoint_silence=endpoint)
            # Same profile + endpoint reuses the model; a new profile or endpoint reloads it.
            self.assertEqual(load.call_count, 3)
            self.assertEqual(load.call_args_list[0].args, (config.model_path("light"), 0.3))
            self.assertEqual(load.call_args_list[1].args, (config.model_path("balanced"), 0.3))
            self.assertEqual(load.call_args_list[2].args, (config.model_path("balanced"), 0.5))
            self.assertEqual(session._model_key, ("balanced", 0.5))
        events = []
        while not session.events.empty():
            events.append(session.events.get_nowait())
        self.assertFalse(any(event["kind"] == "error" for event in events), events)
