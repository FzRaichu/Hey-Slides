"""Windows release entry point and packaged runtime self-test."""
import argparse
import os
from pathlib import Path
import sys
import wave


def self_test(audio_path=None):
    from app import config

    lines, ok = [], True

    def check(name, operation, required=True):
        nonlocal ok
        try:
            lines.append(f"[OK] {name}: {operation()}")
        except Exception as exc:
            ok = ok and not required
            lines.append(f"[{'FAIL' if required else 'UNAVAILABLE'}] {name}: {type(exc).__name__}: {exc}")

    def model(profile):
        from app.live_whisper import LiveWav2Vec2, LiveWhisper
        from app.whisper_recognition import speech_spans
        import numpy as np

        cls = LiveWav2Vec2 if profile in config.WAV2VEC2_LIVE_PROFILES else LiveWhisper
        path = config.PROJECT_ROOT / "models" / config.LIVE_MODEL_PROFILES[profile]["name"]
        recognizer = cls(path)
        if audio_path is None:
            speech_spans(np.zeros(config.SAMPLE_RATE, dtype=np.float32))
            return f"{path.name} loads; local VAD usable"
        with wave.open(str(audio_path), "rb") as stream:
            if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, config.SAMPLE_RATE):
                raise ValueError("Self-test WAV must be 16 kHz mono PCM16")
            pcm = stream.readframes(stream.getnframes())
        text = recognizer.transcribe(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
        if not text:
            raise RuntimeError("The local model returned no transcription for the test WAV")
        return text

    def microphone():
        import sounddevice as sd

        sd.check_input_settings(samplerate=config.SAMPLE_RATE, channels=1, dtype="int16")
        with sd.RawInputStream(samplerate=config.SAMPLE_RATE, channels=1, dtype="int16"):
            return sd.query_devices(kind="input")["name"]

    def powerpoint_com():
        import win32com.client
        return "PowerPoint COM runtime importable"

    check("Application folder", lambda: config.PROJECT_ROOT)
    for profile in config.RELEASE_MODEL_PROFILES:
        check(config.LIVE_MODEL_PROFILES[profile]["label"], lambda profile=profile: model(profile))
    check("Microphone 16 kHz mono", microphone, required=False)
    check("PowerPoint COM", powerpoint_com)
    lines.append("RESULT: " + ("PASS" if ok else "FAIL"))
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    (config.LOG_DIR / "self-test.txt").write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        print(text, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--test-wav", type=Path)
    args = parser.parse_args()
    if args.test_wav and not args.self_test:
        parser.error("--test-wav requires --self-test")
    if args.self_test:
        raise SystemExit(self_test(args.test_wav))
    from app.release_ui import main
    main()
