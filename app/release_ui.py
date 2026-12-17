"""End-user interface for the Windows desktop release."""
from base64 import b64encode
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
from app.powerpoint import PowerPointAdapter, PowerPointCommandError, PowerPointError
from app.session import MicrophoneSession

T = {
    "bg": "#141417", "card": "#1D1D23", "field": "#25252D", "line": "#34343E",
    "ink": "#F5F3FA", "muted": "#B3AFBF", "accent": "#E6DAFF",
    "accent_hover": "#CDB8F5", "button_ink": "#251B36", "soft": "#2C2936",
    "soft_hover": "#393448",
}

MODEL_NAMES = {
    config.WHISPER_FINAL_PROFILE: "Whisper Base",
    config.WHISPER_TINY_PROFILE: "Whisper Tiny",
    config.WAV2VEC2_PROFILE: "Wav2Vec2",
}
DEFAULT_MIC = "Automatic"


def microphone_choices(sd):
    """Pick one usable PortAudio endpoint per physical microphone."""
    default = sd.default.device[0]
    host_names = {i: api["name"] for i, api in enumerate(sd.query_hostapis())}
    groups = []
    for index, device in enumerate(sd.query_devices()):
        name = device["name"].strip()
        low = name.casefold()
        if not device["max_input_channels"] or low.startswith(
            ("microsoft sound mapper", "primary sound capture", "stereo mix", "what u hear")
        ) or "loopback" in low:
            continue
        host = host_names.get(device.get("hostapi"), "")
        candidate = (name, index, host)
        for group in groups:
            known = group[0][0].casefold()
            if low == known or (
                min(len(low), len(known)) == 31
                and (("MME" == host and known.startswith(low))
                     or (group[0][2] == "MME" and low.startswith(known)))
            ):
                group.append(candidate)
                break
        else:
            groups.append([candidate])

    choices = []
    for group in groups:
        name = max((name for name, _, _ in group), key=len)
        for _, index, _ in sorted(group, key=lambda item: (item[1] != default, item[2] != "Windows WASAPI")):
            try:
                sd.check_input_settings(device=index, samplerate=config.SAMPLE_RATE, channels=1, dtype="int16")
            except (sd.PortAudioError, ValueError, OSError):
                continue
            choices.append((name, index, any(item[1] == default for item in group)))
            break
    if not choices:
        return {DEFAULT_MIC: None}
    internal = [item for item in choices if any(
        word in item[0].casefold() for word in ("microphone array", "built-in", "internal microphone")
    )]
    automatic = next((item for item in internal if item[2]), None) or (
        internal[0] if internal else next((item for item in choices if item[2]), choices[0])
    )
    return {DEFAULT_MIC: automatic[1], **{
        name: index for name, index, _ in choices if not internal or index != automatic[1]
    }}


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
        self.model_choices = {MODEL_NAMES[key]: label for label, key in self.profiles.items()}
        self.devices = {DEFAULT_MIC: None}
        self.mics_checked = False
        self.selected_model = tk.StringVar(value=config.LIVE_MODEL_PROFILES[config.installed_release_profile()]["label"])
        self.model_name = tk.StringVar(
            value=next(name for name, label in self.model_choices.items() if label == self.selected_model.get())
        )
        self.selected_device = tk.StringVar(value=DEFAULT_MIC)
        self.record = tk.BooleanVar(value=False)
        self.connection = tk.StringVar(value="Open your presentation and press F5 to start Slide Show.")
        self.listening = tk.StringVar(value="Microphone off")
        self.heard = tk.StringVar(value=self.IDLE_HEARD)
        self.result = tk.StringVar(value="No command yet")
        self.demo = tk.StringVar(value="Slide 1 of 10")
        self.level = tk.StringVar(value="Input level: —")
        self.diagnostics = tk.StringVar(value="Waiting for speech")
        self.log_path = None
        self.preview_key = None
        self.preview_image = None
        self.preview_timer = None
        self.slide_title = tk.StringVar()
        self.slide_position = tk.StringVar()

        root.title("Hey Slides")
        scale = ctk.ScalingTracker.get_window_scaling(root)
        width = max(560, min(860, int(root.winfo_screenwidth() / scale) - 70))
        height = max(540, min(740, int(root.winfo_screenheight() / scale) - 90))
        root.geometry(f"{width}x{height}")
        root.minsize(560, 540)
        root.configure(fg_color=T["bg"])
        self.build()
        self.show_workspace()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll_timer = root.after(50, self.poll_loop)
        self.connection_timer = root.after(1500, self.check_connection)

    @staticmethod
    def label(parent, text="", *, variable=None, size=14, bold=False, color=None, center=False):
        return ctk.CTkLabel(parent, text=text, textvariable=variable, anchor="center" if center else "w",
                            justify="center" if center else "left", wraplength=460,
                            text_color=color or T["ink"], font=("Segoe UI", size, "bold" if bold else "normal"))

    @staticmethod
    def button(parent, text, command, primary=False):
        return ctk.CTkButton(parent, text=text, command=command, height=38, corner_radius=12,
                             fg_color=T["accent"] if primary else T["soft"],
                             hover_color=T["accent_hover"] if primary else T["soft_hover"],
                             text_color=T["button_ink"] if primary else T["ink"],
                             font=("Segoe UI", 13, "bold"))

    @staticmethod
    def dropdown(parent, variable, values, *, width=180, command=None):
        return ctk.CTkOptionMenu(parent, variable=variable, values=list(values), height=34, width=width,
                                 command=command, corner_radius=10,
                                 fg_color=T["field"], button_color=T["soft"], button_hover_color=T["soft_hover"],
                                 text_color=T["ink"], dropdown_fg_color=T["card"],
                                 dropdown_hover_color=T["soft_hover"], dropdown_text_color=T["ink"])

    def build(self):
        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.pack(fill="x", padx=26, pady=(16, 10))
        self.label(header, "Hey Slides", size=22, bold=True).pack(side="left")
        self.model_menu = self.dropdown(
            header, self.model_name, self.model_choices,
            command=lambda name: self.selected_model.set(self.model_choices[name])
        )
        self.model_menu.pack(side="right")

        self.workspace = ctk.CTkFrame(self.root, fg_color="transparent")
        self.workspace.pack(fill="both", expand=True, padx=34)
        self.workspace.bind("<Configure>", lambda _event: self.resize_preview())
        self.welcome = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.label(self.welcome, "Present with your voice", size=34, bold=True, center=True).pack()
        self.label(self.welcome, variable=self.connection, color=T["muted"], center=True).pack(pady=(5, 20))
        self.connect_button = self.button(self.welcome, "Connect to PowerPoint", self.connect, True)
        self.connect_button.pack(ipadx=12)

        self.room = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.room.grid_columnconfigure(0, weight=1)
        self.room.grid_rowconfigure(5, weight=1)
        self.slide_heading = self.label(self.room, variable=self.slide_title, size=20, bold=True, center=True)
        self.slide_heading.grid(row=0, column=0, pady=(4, 1))
        self.label(self.room, variable=self.slide_position, center=True, color=T["muted"]).grid(row=1, column=0)
        self.preview = tk.Label(self.room, bg=T["card"], fg=T["muted"], font=("Segoe UI", 12), bd=0)
        self.preview.bind("<Configure>", lambda _event: self.queue_preview())

        self.setup_panel = ctk.CTkFrame(self.room, fg_color=T["card"], corner_radius=14)
        self.label(self.setup_panel, variable=self.demo, size=21, bold=True, center=True).pack(pady=(8, 1))
        self.label(self.setup_panel, "Microphone", size=12, color=T["muted"], center=True).pack()
        self.device_menu = self.dropdown(self.setup_panel, self.selected_device, self.devices)
        self.device_menu.pack(pady=(2, 3))
        self.label(self.setup_panel, variable=self.level, color=T["muted"], center=True).pack()
        self.meter = ctk.CTkProgressBar(self.setup_panel, height=6, progress_color=T["accent"])
        self.meter.pack(pady=(3, 9))
        self.meter.set(0)
        controls = ctk.CTkFrame(self.room, fg_color="transparent")
        controls.grid(row=3, column=0, pady=(12, 4))
        self.listen_button = self.button(controls, "Start Listening", self.toggle_listening, True)
        self.listen_button.pack(ipadx=16)
        self.label(controls, variable=self.listening, center=True, size=12, color=T["muted"]).pack(pady=(2, 0))
        self.label(self.room, "Transcript", size=14, bold=True).grid(row=4, column=0, sticky="w", pady=(3, 3))
        self.transcript = ctk.CTkTextbox(self.room, height=82, fg_color=T["card"], corner_radius=12,
                                        text_color=T["ink"], font=("Segoe UI", 14), wrap="word",
                                        padx=15, pady=8, state="disabled")
        self.transcript.grid(row=5, column=0, sticky="nsew")
        self.transcript.tag_config("outcome", foreground=T["muted"], spacing3=9)
        self.label(self.room, variable=self.heard, size=12, color=T["muted"]).grid(row=7, column=0, sticky="w")
        self.label(self.room, variable=self.result, size=12, color=T["muted"], center=True).grid(
            row=6, column=0, pady=(3, 0)
        )
        footer = ctk.CTkFrame(self.root, fg_color="transparent")
        footer.pack(before=self.workspace, side="bottom", fill="x", padx=26, pady=12)
        self.setup_button = self.button(footer, "Test Setup", self.toggle_setup)
        self.setup_button.pack(side="left")
        self.button(footer, "Diagnostics", self.show_diagnostics).pack(side="right")

    def show_workspace(self):
        if self.state is None and self.mode == "presentation":
            self.room.pack_forget()
            self.welcome.place(relx=0.5, rely=0.46, anchor="center")
            return
        self.welcome.place_forget()
        self.room.pack(fill="both", expand=True)
        if self.mode == "demo":
            self.preview.grid_remove()
            self.setup_panel.grid(row=2, column=0, sticky="ew", pady=(10, 0))
            self.slide_title.set("Demo Slides")
            self.slide_position.set("Try “Next slide” or “Go to slide four”.")
        else:
            self.setup_panel.grid_remove()
            # Prevent the image's requested size from setting the workspace width.
            self.preview.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
            self.queue_preview()
        self.resize_preview()

    def resize_preview(self):
        self.room.grid_rowconfigure(
            2, minsize=self.preview_height() + 8 if self.mode == "presentation" else 0
        )

    def preview_height(self):
        return max(150, min(340, int(self.workspace.winfo_height() * 0.40)))

    def queue_preview(self):
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
            self.preview_timer = None
        if self.state is not None and self.mode == "presentation" and not self.closing:
            self.preview_timer = self.root.after(100, self.refresh_preview)

    def refresh_preview(self):
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
        self.preview_timer = None
        if self.state is None or self.mode != "presentation":
            return
        size = (max(100, min(760, self.room.winfo_width() - 12)), self.preview_height())
        key = (self.state.name, self.state.slide, size)
        if key == self.preview_key:
            return
        self.preview_key = key
        try:
            data = self.powerpoint.preview_png(self.state.slide, *size)
            image = tk.PhotoImage(master=self.root, data=b64encode(data).decode("ascii")) if data else None
        except (PowerPointError, tk.TclError):
            image = None
        self.preview_image = image
        self.preview.configure(image=image or "", text="" if image else "Slide preview unavailable")

    def reset_preview(self):
        self.preview_key = None
        self.preview_image = None
        self.preview.configure(image="", text="Loading slide preview…")

    def append_transcript(self, text, outcome=""):
        self.transcript.configure(state="normal")
        self.transcript.insert("end", text + "\n")
        if outcome:
            self.transcript.insert("end", outcome + "\n", "outcome")
        lines = int(self.transcript.index("end-1c").split(".")[0])
        if lines > 180:
            self.transcript.delete("1.0", f"{lines - 180}.0")
        self.transcript.see("end")
        self.transcript.configure(state="disabled")

    def clear_transcript(self):
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")
        self.result.set("No command yet")

    def refresh_devices(self):
        import sounddevice as sd

        self.mics_checked = True
        self.level.set("Input level: —")
        try:
            self.devices = microphone_choices(sd)
            if self.devices[DEFAULT_MIC] is None:
                self.level.set("No microphone found. Connect one or check Windows microphone permissions.")
        except (sd.PortAudioError, OSError) as exc:
            self.devices = {DEFAULT_MIC: None}
            self.level.set(f"Microphone unavailable: {exc}")
        self.device_menu.configure(values=list(self.devices))
        if self.selected_device.get() not in self.devices:
            self.selected_device.set(DEFAULT_MIC)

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
            self.setup_button.configure(text="Back to PowerPoint")
            self.refresh_devices()
        else:
            self.mode = "presentation"
            self.setup_button.configure(text="Test Setup")
            self.display_connection()
        self.show_workspace()
        self.clear_transcript()
        self.update_controls()

    def display_connection(self):
        if self.state and self.mode == "presentation":
            self.connection.set(f"{PureWindowsPath(self.state.name).name}\nConnected · Slide {self.state.slide} of {self.state.count}")
            self.slide_title.set(PureWindowsPath(self.state.name).stem)
            self.slide_position.set(f"Connected  ·  Slide {self.state.slide} of {self.state.count}")
            if self.preview_key is None or self.preview_key[:2] != (self.state.name, self.state.slide):
                self.reset_preview()
                self.queue_preview()

    def connection_error(self, exc):
        self.state = None
        self.powerpoint.disconnect()
        self.reset_preview()
        self.connection.set(f"PowerPoint disconnected\n{exc}\nStart Slide Show (F5), then reconnect.")
        if self.mode == "presentation":
            self.stop()
            self.show_workspace()

    def connect(self):
        if self.mode != "presentation":
            return
        self.stop()
        try:
            self.state = self.powerpoint.connect()
            self.clear_transcript()
            self.reset_preview()
            self.display_connection()
            self.show_workspace()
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
                self.display_connection()
            except PowerPointError as exc:
                self.connection_error(exc)
                return
        import sounddevice as sd

        if not self.mics_checked:
            self.refresh_devices()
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
        self.device_menu.configure(state="disabled" if busy or len(self.devices) == 1 else "normal")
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
            self.append_transcript(text)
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
            outcome = f"Slide {slide}" + ("" if changed else " · already there")
            self.result.set(outcome)
            self.append_transcript(text, outcome)
            done = perf_counter()
            speech_end = event.get("speech_end_at")
            self.log("slide_action", command=text, slide=slide, moved=changed, target=self.mode,
                     processing_ms=event["decode_ms"], latency_ms=latency, action_ms=(done - began) * 1000,
                     end_to_end_ms=None if speech_end is None else (done - speech_end) * 1000)
        except (ValueError, PowerPointCommandError) as exc:
            self.result.set(str(exc))
            self.append_transcript(text, str(exc))
        except PowerPointError as exc:
            self.connection_error(exc)
            self.result.set(str(exc))
            self.append_transcript(text, str(exc))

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
                elif kind == "partial":
                    self.heard.set(f"{event['text']} …" if event["text"] else "")
                elif kind == "final":
                    self.heard.set(event["text"] or self.IDLE_HEARD)
                    if event.get("allow_action") and event["text"]:
                        self.handle_final(event)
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
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
        self.stop()
        self.powerpoint.disconnect()
        self.finish_close()

    def finish_close(self):
        if self.session.running:
            self.root.after(50, self.finish_close)
        else:
            self.root.destroy()


def main():
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    ReleaseApp(root)
    root.mainloop()
