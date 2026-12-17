"""Microphone worker. Tkinter stays on the main thread; audio callbacks only queue."""

from collections import deque
import queue
import threading
import time
import uuid
import wave

import numpy as np

from app import config
from app.features import ManualMFCC
from app.recognition import StreamingRecognizer, load_model
from app.live_whisper import LiveWav2Vec2, LiveWhisper, UtteranceRecognizer
from app.command_recognition import CommandRecognizer, align_command_endpoint


class AudioTimeline:
    """Map a stream sample position to the perf_counter time it reached the app.

    Each audio block is stored as (sample index just after the block, callback time).
    A sample inside a block was captured (block_end - sample) / rate seconds before
    the callback fired. Driver/hardware input latency before the callback is not
    visible here, so latencies measured from this are from "audio reached the app".
    """

    def __init__(self, sample_rate, max_blocks=4000):
        self.sample_rate = sample_rate
        self.blocks = deque(maxlen=max_blocks)  # ~100 s of 25 ms blocks
        self.samples = 0

    def add(self, n_samples, received_at):
        self.samples += n_samples
        self.blocks.append((self.samples, received_at))

    def time_of(self, sample):
        match = None
        for end, received_at in reversed(self.blocks):
            if end < sample:
                break
            match = (end, received_at)
        if match is None:
            return None
        end, received_at = match
        return received_at - (end - sample) / self.sample_rate


def speech_end_at(words, base_sample, timeline):
    """perf_counter time of the end of the last recognized word, or None."""
    ends = [float(word["end"]) for word in words or [] if "end" in word]
    if not ends:
        return None
    return timeline.time_of(base_sample + round(max(ends) * timeline.sample_rate))


class MicrophoneSession:
    def __init__(self):
        self.events = queue.Queue()
        self._stop = threading.Event()
        self._thread = None
        self._model = None
        self._model_profile = None
        self._endpoint_silence = None
        self._model_key = None
        self.session_id = ""

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, device=None, model_profile=config.DEFAULT_MODEL_PROFILE,
              command_assist=True, record_audio=False, command_mode="wake", endpoint_silence=None):
        if command_mode not in config.COMMAND_MODES:
            raise ValueError("Unknown command mode")
        if self.running:
            raise RuntimeError("Previous audio session is still stopping. Try again shortly.")
        self._stop.clear()
        self.session_id = uuid.uuid4().hex
        if model_profile not in config.LIVE_MODEL_PROFILES:
            raise ValueError("Unknown microphone model profile")
        model_dir = config.PROJECT_ROOT / "models" / config.LIVE_MODEL_PROFILES[model_profile]["name"]
        self._thread = threading.Thread(target=self._run,
                                        args=(device, model_profile, model_dir, command_assist, record_audio, command_mode, endpoint_silence), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _emit(self, kind, **payload):
        self.events.put({"kind": kind, "session_id": self.session_id, **payload})

    def _run(self, device, model_profile, model_dir, command_assist=True, record_audio=False, command_mode="wake", endpoint_silence=None):
        profile_settings = config.LIVE_MODEL_PROFILES[model_profile]
        buffered = model_profile in config.BUFFERED_LIVE_PROFILES
        command_assist = command_assist and not buffered
        audio = queue.Queue(maxsize=profile_settings["queue_blocks"])
        max_age_ms = profile_settings["max_queue_ms"]
        discontinuity = threading.Event()
        recording = None
        recording_path = None
        recorded_samples = 0
        failed = False

        def callback(indata, frames, timing, status):
            if status:
                discontinuity.set()
            if self._stop.is_set():
                return
            try:
                audio.put_nowait((bytes(indata), time.perf_counter()))
            except queue.Full:
                discontinuity.set()

        try:
            import sounddevice as sd
            self._emit("status", text=f"Loading {profile_settings['label']}...")
            if self._model is None or self._model_profile != model_profile or self._endpoint_silence != endpoint_silence:
                # Release the previous model before loading another profile.
                self._model = None
                if model_profile in config.WHISPER_LIVE_PROFILES:
                    self._model = LiveWhisper(model_dir)
                elif model_profile in config.WAV2VEC2_LIVE_PROFILES:
                    self._model = LiveWav2Vec2(model_dir)
                else:
                    self._model = load_model(model_dir, endpoint_silence)
                self._model_profile = model_profile
                self._endpoint_silence = endpoint_silence
                self._model_key = (model_profile, endpoint_silence)
            if self._stop.is_set():
                return
            recognizer = (UtteranceRecognizer(self._model) if buffered
                          else StreamingRecognizer(self._model, config.SAMPLE_RATE))
            timeline = AudioTimeline(config.SAMPLE_RATE)
            general_base = -recognizer.warm_up(config.SAMPLE_RATE) if not buffered and endpoint_silence is not None else 0
            command_recognizer = CommandRecognizer(self._model, config.SAMPLE_RATE,
                                                  require_prefix=command_mode == "wake") if command_assist else None
            extractor = ManualMFCC()
            rolling = np.empty(0, dtype=np.float32)
            last_features = 0.0
            utterance = 0
            command_utterance = 0
            sd.check_input_settings(device=device, samplerate=config.SAMPLE_RATE,
                                    channels=1, dtype="int16")
            if record_audio:
                config.LOG_DIR.mkdir(parents=True, exist_ok=True)
                recording_path = config.LOG_DIR / f"input-{self.session_id}.wav"
                recording = wave.open(str(recording_path), "wb")
                recording.setparams((1, 2, config.SAMPLE_RATE, 0, "NONE", "not compressed"))
            with sd.RawInputStream(samplerate=config.SAMPLE_RATE,
                                   blocksize=config.AUDIO_BLOCK_SAMPLES,
                                   device=device, channels=1, dtype="int16", callback=callback):
                example = "Next slide" if command_mode == "direct" else "Hey Slides, next slide"
                hint = " | pause after each phrase" if buffered else ""
                self._emit("status", text=f"Listening | say: {example}{hint}")
                while not self._stop.is_set():
                    if discontinuity.is_set():
                        raise RuntimeError("Audio was lost or overflowed. Listening stopped; restart after checking the microphone/load.")
                    try:
                        pcm, received_at = audio.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    age_ms = (time.perf_counter() - received_at) * 1000
                    if age_ms > max_age_ms:
                        raise RuntimeError(f"Audio queue fell behind by over {max_age_ms} ms. Try the Light English model or reduce CPU load.")
                    if recording is not None:
                        recording.writeframesraw(pcm)
                        recorded_samples += len(pcm) // 2
                    timeline.add(len(pcm) // 2, received_at)
                    event = recognizer.feed(pcm)
                    command_event = command_recognizer.feed(pcm) if command_recognizer else None
                    if command_recognizer:
                        command_event = align_command_endpoint(event, command_event, command_recognizer)
                    if (time.perf_counter() - received_at) * 1000 > max_age_ms:
                        raise RuntimeError(f"Recognition exceeded the {max_age_ms} ms stale-audio limit. Try Light English or reduce CPU load.")
                    if discontinuity.is_set():
                        raise RuntimeError("Audio discontinuity detected. Listening stopped; no action was sent for this block.")
                    if self._stop.is_set():
                        break
                    if event and event["changed"]:
                        if event["kind"] == "final":
                            utterance += 1
                        kind = event.pop("kind")
                        if "endpoint_ms" in event:
                            # End of speech -> text ready: the silence already waited, plus the
                            # time since the block that closed the utterance was captured.
                            now = time.perf_counter()
                            event["latency_ms"] = event["endpoint_ms"] + (now - received_at) * 1000
                            event["speech_end_at"] = now - event["latency_ms"] / 1000
                        if kind == "final" and not buffered:
                            end = speech_end_at(event.get("words"), general_base, timeline)
                            if end is not None:
                                event["speech_end_at"] = end
                                event["latency_ms"] = (time.perf_counter() - end) * 1000
                        self._emit(kind, **event, utterance_id=f"{self.session_id}:{utterance}",
                                   queue_ms=age_ms,
                                   # Partial text is shown, never acted on.
                                   allow_action=kind == "final" and not command_assist,
                                   transcript_only=command_assist)
                    if command_event and command_event["kind"] == "final" and command_event["text"]:
                        command_utterance += 1
                        command_event.pop("kind")
                        self._emit("command_final", **command_event,
                                   utterance_id=f"{self.session_id}:command:{command_utterance}",
                                   allow_action=True)
                    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
                    rolling = np.concatenate((rolling, samples))[-config.SAMPLE_RATE:]
                    now = time.perf_counter()
                    if now - last_features >= 0.25:
                        began = time.perf_counter()
                        features = extractor.extract(rolling)
                        self._emit("features", mfcc=features.mfcc, vector=features.vector,
                                   rms=features.rms, peak=float(np.max(np.abs(rolling))),
                                   clipped_fraction=float(np.mean(np.abs(rolling) >= 0.999)),
                                   mfcc_ms=(time.perf_counter() - began) * 1000)
                        last_features = now
            # Preserve the final text on Stop, but never execute its unfinished command.
            tail = None if buffered else recognizer.finish()
            if tail and tail["text"] and not discontinuity.is_set():
                kind = tail.pop("kind")
                self._emit(kind, **tail, utterance_id=f"{self.session_id}:tail", allow_action=False)
        except Exception as exc:
            failed = True
            self._emit("error", text=str(exc))
        finally:
            if recording is not None:
                try:
                    recording.close()
                    self._emit("recording_saved", path=str(recording_path), seconds=recorded_samples / config.SAMPLE_RATE,
                               interrupted=failed or discontinuity.is_set())
                except OSError as exc:
                    self._emit("error", text=f"Could not finalize the diagnostic recording: {exc}")
            self._emit("stopped")
