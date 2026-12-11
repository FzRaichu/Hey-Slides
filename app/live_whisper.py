"""Pause-based microphone input for local fine-tuned speech models."""

from collections import deque
from pathlib import Path
from time import perf_counter

import numpy as np

from app import config
from app.whisper_recognition import speech_spans


class SpeechBuffer:
    """Collect a bounded utterance, keeping the audio just before speech starts."""

    def __init__(self, endpoint_ms=None):
        self.frame_samples = config.AUDIO_BLOCK_SAMPLES
        self.frame_ms = self.frame_samples * 1000 / config.SAMPLE_RATE
        self.pre_roll = deque(maxlen=6)
        # Silence that closes an utterance (default 450 ms = 18 blocks of 25 ms).
        endpoint_ms = config.BUFFERED_ENDPOINT_MS if endpoint_ms is None else endpoint_ms
        self.trailing_frames = max(1, round(endpoint_ms / self.frame_ms))
        self.endpoint_ms = self.trailing_frames * self.frame_ms
        self.max_frames = 8 * config.SAMPLE_RATE // self.frame_samples
        self.frames = []
        self.quiet_frames = 0
        self.discarding = False

    def feed(self, pcm):
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        active = float(np.sqrt(np.mean(samples ** 2))) >= 0.006
        if not self.frames and not self.discarding:
            if active:
                self.frames = [*self.pre_roll, samples]
                self.pre_roll.clear()
            else:
                self.pre_roll.append(samples)
            return None

        self.quiet_frames = 0 if active else self.quiet_frames + 1
        if not self.discarding:
            self.frames.append(samples)
        if self.quiet_frames >= self.trailing_frames:
            utterance = np.concatenate(self.frames) if self.frames else None
            self.frames.clear()
            self.quiet_frames = 0
            self.discarding = False
            return utterance
        if len(self.frames) >= self.max_frames:
            # Wait for a new boundary before permitting actions again.
            self.frames.clear()
            self.discarding = True
        return None


def warm_up(model, runs=2):
    """Decode a little quiet noise so the first real command is not slowed by PyTorch's
    first-run setup (measured: first final ~4 s late without this)."""
    noise = np.random.default_rng(0).normal(0, 0.003, config.SAMPLE_RATE).astype(np.float32)
    for _ in range(runs):
        model.transcribe(noise, check_speech=False)
    speech_spans(noise)  # load the VAD model as well


class LiveWhisper:
    def __init__(self, path):
        path = Path(path)
        if not (path / "model.safetensors").is_file():
            raise FileNotFoundError(f"Local Whisper checkpoint missing: {path}")
        try:
            import torch
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
        except ImportError as exc:
            raise RuntimeError("Whisper needs PyTorch and Transformers in this Python environment.") from exc

        self.torch = torch
        torch.set_num_threads(config.inference_threads())
        self.processor = WhisperProcessor.from_pretrained(path, local_files_only=True)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        )
        self.model.eval()
        warm_up(self)

    def transcribe(self, samples, check_speech=True):
        # A loud sound can open the buffer. Confirm speech before decoding a final.
        # Partials skip this: the VAD rejects the first few hundred ms of an utterance,
        # and partial text is display-only.
        if check_speech and not speech_spans(samples):
            return ""
        audio = self.processor.feature_extractor(samples, sampling_rate=config.SAMPLE_RATE,
                                                 return_tensors="pt", return_attention_mask=True)
        with self.torch.inference_mode():
            tokens = self.model.generate(**audio, do_sample=False, max_new_tokens=64)
        return self.processor.batch_decode(tokens, skip_special_tokens=True)[0].strip()


class LiveWav2Vec2:
    def __init__(self, path):
        path = Path(path)
        if not (path / "model.safetensors").is_file():
            raise FileNotFoundError(f"Local Wav2Vec2 checkpoint missing: {path}")
        try:
            import torch
            from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        except ImportError as exc:
            raise RuntimeError("Wav2Vec2 needs PyTorch and Transformers in this Python environment.") from exc

        self.torch = torch
        torch.set_num_threads(config.inference_threads())
        self.processor = Wav2Vec2Processor.from_pretrained(path, local_files_only=True)
        self.model = Wav2Vec2ForCTC.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        ).eval()
        warm_up(self)

    def transcribe(self, samples, check_speech=True):
        if check_speech and not speech_spans(samples):
            return ""
        audio = self.processor.feature_extractor(
            samples, sampling_rate=config.SAMPLE_RATE, return_tensors="pt"
        )
        with self.torch.inference_mode():
            tokens = self.model(input_values=audio.input_values).logits.argmax(dim=-1)
        return self.processor.batch_decode(tokens)[0].strip()


PARTIAL_MIN_MS = 300        # do not guess from less audio than this
PARTIAL_INTERVAL_MS = 400   # re-decode the growing utterance at most this often


class UtteranceRecognizer:
    """Pause-based recognizer that also shows partial text while the user speaks.

    While speech is ongoing, the audio collected so far is re-transcribed every
    PARTIAL_INTERVAL_MS of new audio (slower models get a longer interval) and
    emitted as a "partial" event. Partials are display-only; only the "final"
    event at the end of the utterance may move a slide.
    """

    def __init__(self, model, partials=True, endpoint_ms=None):
        self.model = model
        self.buffer = SpeechBuffer(endpoint_ms)
        self.partials = partials
        self._reset_partial()

    def _reset_partial(self):
        self.partial_at = 0
        self.partial_text = ""
        self.partial_interval_ms = PARTIAL_INTERVAL_MS

    def feed(self, pcm):
        began = perf_counter()
        utterance = self.buffer.feed(pcm)
        if utterance is None:
            return self._partial()
        shown = self.partial_text
        self._reset_partial()
        text = self.model.transcribe(utterance)
        # Emit an empty final too when partial text was shown, so the UI can clear it.
        return {"kind": "final", "text": text, "words": [], "changed": bool(text or shown),
                "decode_ms": (perf_counter() - began) * 1000,
                "audio_ms": len(utterance) * 1000 / config.SAMPLE_RATE,
                # Silence already waited before this decode started (part of end-to-end latency).
                "endpoint_ms": self.buffer.endpoint_ms}

    def _partial(self):
        buffer = self.buffer
        if not buffer.frames or buffer.discarding:
            if self.partial_at:
                self._reset_partial()
            return None
        # Once the speaker goes quiet, keep the CPU free for the final decode.
        if not self.partials or buffer.quiet_frames:
            return None
        heard_ms = len(buffer.frames) * buffer.frame_samples * 1000 / config.SAMPLE_RATE
        if heard_ms < PARTIAL_MIN_MS or heard_ms - self.partial_at < self.partial_interval_ms:
            return None
        began = perf_counter()
        text = self.model.transcribe(np.concatenate(buffer.frames), check_speech=False)
        decode_ms = (perf_counter() - began) * 1000
        self.partial_at = heard_ms
        # A slow model must not fall behind the microphone: space out its partials.
        self.partial_interval_ms = max(PARTIAL_INTERVAL_MS, 1.5 * decode_ms)
        changed = bool(text) and text != self.partial_text
        if text:
            self.partial_text = text
        return {"kind": "partial", "text": text, "words": [], "changed": changed,
                "decode_ms": decode_ms, "audio_ms": heard_ms}
