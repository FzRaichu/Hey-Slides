import tempfile
from pathlib import Path
from queue import Queue
import unittest
from unittest.mock import patch

import customtkinter as ctk

from app import config
from app.powerpoint import PowerPointAdapter
from app.release_ui import ReleaseApp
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
        self.ui.selected_device.set("1: USB mic")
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


if __name__ == "__main__":
    unittest.main()
