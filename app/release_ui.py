"""End-user interface for the Windows desktop release."""
from datetime import datetime
import json
import math
from pathlib import PureWindowsPath
from queue import Empty
from time import perf_counter
import tkinter as tk

import customtkinter as ctk

from app import config
from app.commands import CommandParser, SlideDeck
from app.demo_view import THEME as T
from app.powerpoint import PowerPointAdapter, PowerPointCommandError, PowerPointError
from app.session import MicrophoneSession


class ReleaseApp:
    IDLE_HEARD = "Live transcript appears here while you speak."

    def __init__(self, root, powerpoint=None, session=None):
        self.root = root
        self.powerpoint = powerpoint if powerpoint is not None else PowerPointAdapter()
        self.session = session if session is not None else MicrophoneSession()
        self.state = None
        self.deck = SlideDeck(count=10)
        self.parser = CommandParser(require_prefix=False)
        self.mode = "presentation"
        self.active_session = None
        self.closing = False
        self.profiles = {config.LIVE_MODEL_PROFILES[key]["label"]: key for key in config.RELEASE_MODEL_PROFILES}
        self.devices = {"Default microphone": None}
        # Start on the default model, or on the first release model that is actually installed.
        self.selected_model = tk.StringVar(value=config.LIVE_MODEL_PROFILES[config.installed_release_profile()]["label"])
        self.selected_device = tk.StringVar(value="Default microphone")
        self.record = tk.BooleanVar(value=False)
        self.connection = tk.StringVar(value="PowerPoint disconnected\nOpen your presentation and press F5 to start Slide Show.")
        self.listening = tk.StringVar(value="Microphone off")
        self.result = tk.StringVar(value="No command yet")
        self.heard = tk.StringVar(value=self.IDLE_HEARD)
        self.demo = tk.StringVar(value="Slide 1 of 10")
        self.level = tk.StringVar(value="Input level: —")
        self.diagnostics = tk.StringVar(value="Waiting for speech")
        self.log_path = None

        root.title("Hey Slides")
        root.geometry("610x595")
        root.minsize(535, 550)
        root.configure(fg_color=T["bg"])
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll_timer = root.after(50, self.poll_loop)
        self.connection_timer = root.after(1500, self.check_connection)

    @staticmethod
    def label(parent, text="", *, variable=None, size=14, bold=False, color=None):
        return ctk.CTkLabel(parent, text=text, textvariable=variable, anchor="w", justify="left",
                            wraplength=470, text_color=color or T["ink"],
                            font=("Segoe UI", size, "bold" if bold else "normal"))

    @staticmethod
    def button(parent, text, command, primary=False):
        return ctk.CTkButton(parent, text=text, command=command, height=38,
                             fg_color=T["accent"] if primary else T["soft"],
                             hover_color=T["accent_hover"] if primary else T["soft_hover"],
                             text_color="white" if primary else T["ink"])

    @staticmethod
    def dropdown(parent, variable, values):
        return ctk.CTkOptionMenu(parent, variable=variable, values=list(values), height=35,
                                 fg_color=T["field"], button_color=T["soft"], button_hover_color=T["soft_hover"],
                                 text_color=T["ink"], dropdown_fg_color=T["card"], dropdown_text_color=T["ink"])

    def build(self):
        shell = ctk.CTkFrame(self.root, fg_color="transparent")
        shell.pack(fill="both", expand=True, padx=24, pady=19)
        self.label(shell, "Hey Slides", size=27, bold=True).pack(anchor="w")
        self.model_menu = self.dropdown(shell, self.selected_model, self.profiles)
        self.model_menu.pack(anchor="w", pady=(5, 14))

        self.card = ctk.CTkFrame(shell, fg_color=T["card"], corner_radius=16)
        self.card.pack(fill="both", expand=True)
        self.presentation_panel = ctk.CTkFrame(self.card, fg_color="transparent")
        self.presentation_panel.pack(fill="x", padx=19, pady=(15, 0))
        self.connect_button = self.button(self.presentation_panel, "Connect to PowerPoint", self.connect, True)
        self.connect_button.pack(anchor="w")
        self.label(self.presentation_panel, variable=self.connection).pack(anchor="w", pady=(7, 0))

        self.setup_panel = ctk.CTkFrame(self.card, fg_color="transparent")
        self.label(self.setup_panel, "Test Setup · Demo Slides", size=18, bold=True).pack(anchor="w")
        self.label(self.setup_panel, "Try “Next slide” or “Go to slide four”.").pack(anchor="w")
        self.device_menu = self.dropdown(self.setup_panel, self.selected_device, self.devices)
        self.device_menu.pack(fill="x", pady=(5, 3))
        self.label(self.setup_panel, variable=self.level, color=T["muted"]).pack(anchor="w")
        self.meter = ctk.CTkProgressBar(self.setup_panel, height=6, progress_color=T["accent"])
        self.meter.pack(fill="x")
        self.meter.set(0)
        demo_card = ctk.CTkFrame(self.setup_panel, fg_color=T["slide"], corner_radius=9)
        demo_card.pack(fill="x", pady=(7, 1))
        self.label(demo_card, variable=self.demo, size=20, bold=True, color=T["slide_caption"]).pack(
            anchor="w", padx=12, pady=6
        )

        controls = ctk.CTkFrame(self.card, fg_color="transparent")
        controls.pack(fill="x", padx=19, pady=(9, 12))
        self.listen_button = self.button(controls, "Start Listening", self.toggle_listening, True)
        self.listen_button.pack(side="left")
        self.label(controls, variable=self.listening, color=T["muted"]).pack(side="left", padx=12)

        live_panel = ctk.CTkFrame(shell, fg_color=T["soft"], corner_radius=12)
        live_panel.pack(fill="x", pady=(9, 0))
        self.label(live_panel, "Hearing", size=12, bold=True, color=T["accent"]).pack(anchor="w", padx=12, pady=(4, 0))
        self.label(live_panel, variable=self.heard, color=T["muted"]).pack(anchor="w", padx=12, pady=(0, 4))

        result_panel = ctk.CTkFrame(shell, fg_color=T["soft"], corner_radius=12)
        result_panel.pack(fill="x", pady=(7, 7))
        self.label(result_panel, "Last command", size=12, bold=True, color=T["accent"]).pack(anchor="w", padx=12, pady=(4, 0))
        self.label(result_panel, variable=self.result).pack(anchor="w", padx=12, pady=(0, 4))

        footer = ctk.CTkFrame(shell, fg_color="transparent")
        footer.pack(fill="x")
        self.setup_button = self.button(footer, "Test Setup", self.toggle_setup)
        self.setup_button.pack(side="left")
        self.button(footer, "Diagnostics", self.show_diagnostics).pack(side="right")

    def refresh_devices(self):
        import sounddevice as sd

        self.devices = {"Default microphone": None}
        try:
            self.devices.update({f"{index}: {item['name']}": index
                                 for index, item in enumerate(sd.query_devices()) if item["max_input_channels"]})
            if len(self.devices) == 1:
                self.level.set("No microphone found. Connect one or check Windows microphone permissions.")
        except (sd.PortAudioError, OSError) as exc:
            self.level.set(f"Microphone unavailable: {exc}")
        self.device_menu.configure(values=list(self.devices))
        if self.selected_device.get() not in self.devices:
            self.selected_device.set("Default microphone")

    def show_diagnostics(self):
        dialog = getattr(self, "diagnostics_window", None)
        if dialog is not None and dialog.winfo_exists():
            dialog.lift()
            return
        dialog = self.diagnostics_window = ctk.CTkToplevel(self.root)
        dialog.title("Hey Slides · Diagnostics")
        dialog.geometry("480x235")
        dialog.configure(fg_color=T["card"])
        self.label(dialog, "Diagnostics", size=19, bold=True).pack(anchor="w", padx=16, pady=(12, 2))
        self.label(dialog, variable=self.diagnostics).pack(anchor="w", padx=16)
        self.label(dialog, f"Local logs: {config.LOG_DIR}", size=12, color=T["muted"]).pack(anchor="w", padx=16, pady=5)
        self.record_checkbox = ctk.CTkCheckBox(
            dialog, text="Save audio for the next session", variable=self.record, text_color=T["ink"]
        )
        self.record_checkbox.pack(anchor="w", padx=16, pady=5)
        self.update_controls()

    def toggle_setup(self):
        self.stop()
        if self.mode == "presentation":
            self.mode = "demo"
            self.deck.index = 0
            self.demo.set("Slide 1 of 10")
            self.presentation_panel.pack_forget()
            self.setup_panel.pack(before=self.listen_button.master, fill="x", padx=19, pady=(8, 0))
            self.setup_button.configure(text="Back to PowerPoint")
            self.refresh_devices()
        else:
            self.mode = "presentation"
            self.setup_panel.pack_forget()
            self.presentation_panel.pack(before=self.listen_button.master, fill="x", padx=19, pady=(15, 0))
            self.setup_button.configure(text="Test Setup")
        self.result.set("No command yet")
        self.update_controls()

    def display_connection(self):
        if self.state:
            self.connection.set(f"{PureWindowsPath(self.state.name).name}\nConnected · Slide {self.state.slide} of {self.state.count}")

    def connection_error(self, exc):
        self.state = None
        self.powerpoint.disconnect()
        self.connection.set(f"PowerPoint disconnected\n{exc}\nStart Slide Show (F5), then reconnect.")
        if self.mode == "presentation":
            self.stop()

    def connect(self):
        if self.mode != "presentation":
            return
        self.stop()
        try:
            self.state = self.powerpoint.connect()
            self.display_connection()
        except PowerPointError as exc:
            self.connection_error(exc)

    def check_connection(self):
        if self.closing:
            return
        if self.state is not None and self.mode == "presentation":
            try:
                self.state = self.powerpoint.snapshot()
                self.display_connection()
            except PowerPointError as exc:
                self.connection_error(exc)
        self.connection_timer = self.root.after(1500, self.check_connection)

    def toggle_listening(self):
        if self.active_session is not None:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.closing or self.session.running:
            return
        if self.mode == "presentation":
            if self.state is None:
                self.result.set("Start Slide Show (F5), then select Connect to PowerPoint.")
                return
            try:
                self.state = self.powerpoint.snapshot()
            except PowerPointError as exc:
                self.connection_error(exc)
                return
        import sounddevice as sd

        device = self.devices[self.selected_device.get()]
        try:
            sd.check_input_settings(device=device, samplerate=config.SAMPLE_RATE, channels=1, dtype="int16")
        except (sd.PortAudioError, ValueError, OSError) as exc:
            self.result.set("Microphone unavailable. Check Windows microphone permissions or select a device in Test Setup.")
            self.log("microphone_unavailable", message=str(exc))
            return
        profile = self.profiles[self.selected_model.get()]
        try:
            self.session.start(device, model_profile=profile,
                               command_assist=False, record_audio=self.record.get(), command_mode="direct")
        except (RuntimeError, ValueError) as exc:
            self.listening.set(str(exc))
            return
        self.active_session = self.session.session_id
        self.parser.reset()
        self.listening.set("Preparing microphone…")
        self.log("start", model=profile, target=self.mode, microphone=self.selected_device.get())
        self.update_controls()

    def stop(self):
        self.active_session = None
        self.parser.reset()
        self.session.stop()
        self.listening.set("Microphone off")
        self.heard.set(self.IDLE_HEARD)
        self.meter.set(0)
        self.update_controls()

    def update_controls(self):
        busy = self.session.running or self.active_session is not None
        self.model_menu.configure(state="disabled" if busy else "normal")
        self.device_menu.configure(state="disabled" if busy else "normal")
        self.listen_button.configure(text="Stop" if self.active_session else "Start Listening",
                                     state="disabled" if busy and not self.active_session else "normal")
        checkbox = getattr(self, "record_checkbox", None)
        if checkbox is not None and checkbox.winfo_exists():
            checkbox.configure(state="disabled" if busy else "normal")

    def log(self, kind, **payload):
        try:
            if self.log_path is None:
                config.LOG_DIR.mkdir(parents=True, exist_ok=True)
                self.log_path = config.LOG_DIR / f"release-{datetime.now():%Y%m%d-%H%M%S-%f}.jsonl"
            with self.log_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"at": datetime.now().isoformat(), "kind": kind, **payload}) + "\n")
        except OSError as exc:
            self.diagnostics.set(f"Local log unavailable: {exc}")

    def handle_final(self, event):
        text = event["text"]
        began = perf_counter()
        decision = self.parser.accept(text, event["utterance_id"])
        latency = event.get("latency_ms")
        self.diagnostics.set(f"Heard: {text}\nProcessing: {event['decode_ms']:.0f} ms"
                             + (f"\nEnd of speech → text: {latency:.0f} ms" if latency is not None else ""))
        if not decision.action:
            return
        try:
            if self.mode == "demo":
                changed = self.deck.apply(decision.action, decision.target_slide)
                slide = self.deck.index + 1
                self.demo.set(f"Slide {slide} of {self.deck.count}")
            elif self.state is not None:
                result = self.powerpoint.apply(decision.action, decision.target_slide)
                self.state, changed = result.state, result.moved
                slide = self.state.slide
                self.display_connection()
            else:
                self.stop()
                return
            self.result.set(f"{text} → Slide {slide}" + ("" if changed else " (already there)"))
            done = perf_counter()
            speech_end = event.get("speech_end_at")
            self.log("slide_action", command=text, slide=slide, moved=changed, target=self.mode,
                     processing_ms=event["decode_ms"], latency_ms=latency,
                     action_ms=(done - began) * 1000,
                     # End of speech -> slide moved, including UI polling and the slide command.
                     end_to_end_ms=None if speech_end is None else (done - speech_end) * 1000)
        except (ValueError, PowerPointCommandError) as exc:
            self.result.set(str(exc))
        except PowerPointError as exc:
            self.connection_error(exc)
            self.result.set(str(exc))

    def poll(self):
        if self.closing:
            return
        try:
            for _ in range(100):
                event = self.session.events.get_nowait()
                kind = event["kind"]
                if kind == "recording_saved":
                    self.log(kind, path=event["path"], seconds=event["seconds"], interrupted=event["interrupted"])
                if event["session_id"] != self.active_session:
                    continue
                if kind == "status":
                    self.listening.set("Listening" if event["text"].startswith("Listening") else "Loading model…")
                elif kind == "features" and self.mode == "demo":
                    dbfs = 20 * math.log10(max(event["rms"], 1e-6))
                    self.meter.set(max(0, min((dbfs + 60) / 60, 1)))
                    self.level.set(f"Input level: {dbfs:.0f} dBFS")
                elif kind == "partial" and event["text"]:
                    self.heard.set(f"{event['text']} …")
                elif kind == "final" and event["text"]:
                    self.heard.set(event["text"])
                    if event.get("allow_action"):
                        self.handle_final(event)
                elif kind == "final":
                    # Speech check rejected the utterance: drop the stale partial text.
                    self.heard.set("…")
                elif kind == "error":
                    self.stop()
                    self.listening.set("Microphone off")
                    message = event["text"]
                    if "portaudio" in message.lower() or "error querying device" in message.lower():
                        message = "Microphone unavailable. Check Windows microphone permissions or select a device in Test Setup."
                    self.result.set(message)
                    self.log(kind, message=event["text"])
                elif kind == "stopped":
                    self.stop()
        except Empty:
            pass
        self.update_controls()

    def poll_loop(self):
        self.poll()
        if not self.closing:
            self.poll_timer = self.root.after(50, self.poll_loop)

    def close(self):
        self.closing = True
        self.root.after_cancel(self.poll_timer)
        self.root.after_cancel(self.connection_timer)
        self.stop()
        self.powerpoint.disconnect()
        self.finish_close()

    def finish_close(self):
        if self.session.running:
            self.root.after(50, self.finish_close)
        else:
            self.root.destroy()


def main():
    ctk.set_appearance_mode("light")
    root = ctk.CTk()
    ReleaseApp(root)
    root.mainloop()
