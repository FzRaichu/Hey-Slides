import tempfile
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk
import sounddevice as sd

from app import config
from app.powerpoint import PowerPointAdapter
from app.release_ui import DEFAULT_MIC, ReleaseApp, microphone_choices
from tests.test_powerpoint import fake_application


class FakeSession:
    def __init__(self):
        self.events = Queue()
        self.running = False
        self.session_id = ""
        self.last_start = None
        self.counter = 0

    def start(self, device, **settings):
        self.running = True
        self.counter += 1
        self.session_id = str(self.counter)
        self.last_start = device, settings

    def stop(self):
        self.running = False


class ReleaseUITests(unittest.TestCase):
    def setUp(self):
        self.root = ctk.CTk()
        self.root.withdraw()
        self.session = FakeSession()
        self.application, self.window = fake_application()
        self.ui = ReleaseApp(self.root, PowerPointAdapter(lambda: self.application), self.session)
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(config, "LOG_DIR", Path(temp)))
        self.enterContext(patch("sounddevice.check_input_settings"))

    def tearDown(self):
        # CustomTkinter schedules widget callbacks even when the test root is withdrawn.
        for timer in self.root.tk.call("after", "info"):
            self.root.tk.call("after", "cancel", timer)
        self.ui.close()

    def command(self, text, session_id=None):
        sid = session_id or self.session.session_id
        self.session.events.put({"kind": "final", "text": text, "allow_action": True,
                                 "session_id": sid, "utterance_id": sid + text, "decode_ms": 150})
        self.ui.poll()

    def test_three_fine_tuned_models_and_explicit_start(self):
        self.assertEqual(len(self.ui.model_menu.cget("values")), len(config.RELEASE_MODEL_PROFILES))
        self.assertTrue(all("Fine-tuned" in label for label in self.ui.profiles))
        self.assertEqual(self.ui.profiles[self.ui.selected_model.get()], config.installed_release_profile())
        self.ui.connect()
        self.assertIn("Connected", self.ui.connection.get())
        self.assertIsNone(self.session.last_start)
        self.ui.start()
        self.assertTrue(self.session.running)
        self.command("next slide")
        self.assertEqual(self.window.View.index, 2)
        self.ui.stop()
        self.command("previous slide")
        self.assertEqual(self.window.View.index, 2)

    def test_test_setup_targets_only_demo_even_with_powerpoint_connected(self):
        self.ui.connect()
        self.ui.start()
        stale = self.session.session_id
        with patch("sounddevice.query_devices", return_value=[
            {"name": "Speakers", "max_input_channels": 0},
            {"name": "USB mic", "max_input_channels": 1},
        ]):
            self.ui.toggle_setup()
        self.assertFalse(self.session.running)
        self.assertIsNotNone(self.ui.state)
        self.ui.selected_device.set("USB mic")
        self.ui.start()
        self.assertEqual(self.session.last_start[0], 1)
        self.command("next slide", stale)
        self.assertEqual(self.ui.deck.index, 0)
        self.command("go to slide seven")
        self.assertEqual(self.ui.deck.index, 6)
        self.assertEqual(self.window.View.index, 1)
        self.ui.toggle_setup()
        self.command("next slide")
        self.assertEqual(self.window.View.index, 1)

    def test_partial_text_is_shown_live_but_never_moves_a_slide(self):
        self.ui.connect()
        self.ui.start()
        sid = self.session.session_id
        self.session.events.put({"kind": "partial", "text": "go to slide", "allow_action": False,
                                 "session_id": sid, "utterance_id": sid + ":0", "decode_ms": 150})
        self.ui.poll()
        self.assertEqual(self.ui.heard.get(), "go to slide …")
        self.assertEqual(self.window.View.index, 1)
        self.command("go to slide four")
        self.assertEqual(self.ui.heard.get(), "go to slide four")
        self.assertEqual(self.window.View.index, 4)
        self.ui.stop()
        self.assertEqual(self.ui.heard.get(), ReleaseApp.IDLE_HEARD)

    def test_latency_is_shown_and_logged_end_to_end(self):
        from time import perf_counter

        self.ui.connect()
        self.ui.start()
        sid = self.session.session_id
        self.session.events.put({"kind": "final", "text": "next slide", "allow_action": True,
                                 "session_id": sid, "utterance_id": sid + ":1", "decode_ms": 170,
                                 "latency_ms": 620, "speech_end_at": perf_counter() - 0.62})
        self.ui.poll()
        self.assertIn("620 ms", self.ui.diagnostics.get())
        entries = [line for line in self.ui.log_path.read_text(encoding="utf-8").splitlines()
                   if "slide_action" in line]
        import json
        action = json.loads(entries[-1])
        self.assertEqual(action["latency_ms"], 620)
        self.assertGreaterEqual(action["end_to_end_ms"], 620)

    def test_no_slideshow_and_missing_microphone_show_guidance(self):
        self.application.SlideShowWindows.items = []
        self.ui.connect()
        self.assertIn("Start Slide Show", self.ui.connection.get())
        self.ui.start()
        self.assertIsNone(self.session.last_start)
        with patch("sounddevice.query_devices", return_value=[]):
            self.ui.toggle_setup()
        self.assertIn("No microphone found", self.ui.level.get())
        with patch("sounddevice.check_input_settings", side_effect=ValueError("no device")):
            self.ui.start()
        self.assertIn("Microphone unavailable", self.ui.result.get())
        self.assertIsNone(self.session.last_start)

    def test_transcript_includes_ordinary_speech_without_action(self):
        self.ui.connect()
        self.ui.start()
        self.command("today we explain our project")
        self.command("next slide")
        self.assertIn("today we explain our project", self.ui.transcript.get("1.0", "end"))
        self.assertIn("Slide 2", self.ui.transcript.get("1.0", "end"))
        self.assertEqual(self.window.View.calls, [(2, 0)])
        self.ui.transcript.insert("end", "typing should be disabled")
        self.assertNotIn("typing should be disabled", self.ui.transcript.get("1.0", "end"))

    def test_preview_refreshes_for_new_slide_and_stays_out_of_demo(self):
        self.ui.connect()
        with patch.object(self.ui.powerpoint, "preview_png", return_value=None) as export:
            self.ui.refresh_preview()
            self.ui.refresh_preview()
            self.assertEqual([args.args[0] for args in export.call_args_list], [1])
            self.ui.start()
            self.command("next slide")
            self.ui.refresh_preview()
            self.assertEqual([args.args[0] for args in export.call_args_list], [1, 2])
            self.ui.toggle_setup()
            self.ui.refresh_preview()
            self.assertEqual(export.call_count, 2)


class MicrophoneChoiceTests(unittest.TestCase):
    def test_auto_prefers_laptop_and_lists_distinct_usable_external_devices(self):
        internal = "Microphone Array (Realtek(R) Audio)"
        devices = [
            ("Microsoft Sound Mapper - Input", 0),
            (internal[:31], 0), (internal, 1),
            ("Headset Microphone (USB)", 0), ("Headset Microphone (USB)", 1),
            ("Unsupported microphone", 1), ("Stereo Mix (Realtek)", 1),
        ]
        audio = SimpleNamespace(
            default=SimpleNamespace(device=[4, 0]), PortAudioError=sd.PortAudioError,
            query_hostapis=lambda: [{"name": "MME"}, {"name": "Windows WASAPI"}],
            query_devices=lambda: [{"name": name, "hostapi": api, "max_input_channels": 2}
                                   for name, api in devices],
        )

        def check(device, **settings):
            if device in (1, 5):
                raise sd.PortAudioError("Unsupported rate")

        audio.check_input_settings = Mock(side_effect=check)
        self.assertEqual(microphone_choices(audio), {DEFAULT_MIC: 2, "Headset Microphone (USB)": 4})


if __name__ == "__main__":
    unittest.main()
