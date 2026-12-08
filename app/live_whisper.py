"""Pause-based microphone input for local fine-tuned speech models."""

from collections import deque
from pathlib import Path
from time import perf_counter

import numpy as np

from app import config
from app.whisper_recognition import speech_spans


class SpeechBuffer:
    """Collect a bounded utterance, keeping the audio just before speech starts."""

    def __init__(self):
        self.frame_samples = config.AUDIO_BLOCK_SAMPLES
        self.pre_roll = deque(maxlen=6)
        self.trailing_frames = 18  # 450 ms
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


class LiveWhisper:
    def __init__(self, path):
        path = Path(path)
        if not (path / "model.safetensors").is_file():
            raise FileNotFoundError(f"Fine-tuned local checkpoint missing: {path}")
        try:
            import torch
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
        except ImportError as exc:
            raise RuntimeError("Whisper Pilot needs PyTorch and Transformers in this Python environment.") from exc

        self.torch = torch
        torch.set_num_threads(4)
        self.processor = WhisperProcessor.from_pretrained(path, local_files_only=True)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        )
        self.model.eval()

    def transcribe(self, samples):
        # A loud sound can open the buffer. Confirm speech before decoding.
        if not speech_spans(samples):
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
            raise FileNotFoundError(f"Fine-tuned local checkpoint missing: {path}")
        try:
            import torch
            from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        except ImportError as exc:
            raise RuntimeError("Wav2Vec2 needs PyTorch and Transformers in this Python environment.") from exc

        self.torch = torch
        torch.set_num_threads(4)
        self.processor = Wav2Vec2Processor.from_pretrained(path, local_files_only=True)
        self.model = Wav2Vec2ForCTC.from_pretrained(
            path, local_files_only=True, use_safetensors=True
        ).eval()

    def transcribe(self, samples):
        if not speech_spans(samples):
            return ""
        audio = self.processor.feature_extractor(
            samples, sampling_rate=config.SAMPLE_RATE, return_tensors="pt"
        )
        with self.torch.inference_mode():
            tokens = self.model(input_values=audio.input_values).logits.argmax(dim=-1)
        return self.processor.batch_decode(tokens)[0].strip()


class UtteranceRecognizer:
    def __init__(self, model):
        self.model = model
        self.buffer = SpeechBuffer()

    def feed(self, pcm):
        began = perf_counter()
        utterance = self.buffer.feed(pcm)
        if utterance is None:
            return None
        text = self.model.transcribe(utterance)
        return {"kind": "final", "text": text, "words": [], "changed": bool(text),
                "decode_ms": (perf_counter() - began) * 1000}
