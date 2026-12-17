"""
config.py — SATU tempat untuk semua pengaturan proyek.

Semua file lain meng-import nilai dari sini, bukan menulis angkanya sendiri.
Kalau suatu saat kamu mau mengganti sample rate atau daftar perintah,
cukup ubah di file ini saja.
"""

from pathlib import Path
import os
import sys

# ---------------------------------------------------------------------------
# Lokasi folder
# ---------------------------------------------------------------------------
# __file__ = .../voice-slide/app/config.py
# .parent  = .../voice-slide/app
# .parent  = .../voice-slide          <- ini akar proyek
# Saat dijalankan sebagai .exe (PyInstaller), akar = folder tempat .exe berada,
# sehingga folder models/ dan logs/ berada di samping HeySlides.exe.
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data" / "speech_commands"   # hasil ekstrak dataset
REPORT_DIR = PROJECT_ROOT / "report"                   # bahan untuk laporan

# ---------------------------------------------------------------------------
# Format audio
# ---------------------------------------------------------------------------
SAMPLE_RATE = 16_000      # Speech Commands direkam 16 kHz
CLIP_SECONDS = 1.0        # setiap klip dataset panjangnya maksimal 1 detik
CLIP_SAMPLES = int(SAMPLE_RATE * CLIP_SECONDS)   # = 16000 sampel

# ---------------------------------------------------------------------------
# Kosakata
# ---------------------------------------------------------------------------
# 20 kata perintah yang dipakai aplikasi
COMMANDS = [
    "right", "left",            # navigasi: slide berikut / sebelumnya
    "up", "down",               # lompat ke slide pertama / terakhir
    "go", "stop",               # mulai presentasi / layar hitam
    "on", "off",                # laser pointer nyala / mati
    "yes", "no",                # konfirmasi
    "zero", "one", "two", "three", "four",
    "five", "six", "seven", "eight", "nine",   # angka untuk "go <angka>"
]

WAKE_WORD = "marvin"            # hanya untuk eksperimen dataset lama, bukan prefix aplikasi

# Kelas khusus (bukan kata di dataset, tapi label buatan kita)
UNKNOWN = "_unknown_"           # semua kata lain di dataset digabung jadi satu kelas
SILENCE = "_silence_"           # potongan dari rekaman noise latar

BACKGROUND_NOISE_DIR = "_background_noise_"   # nama folder noise di dataset

# Semua label yang akan dikenali model: 20 + 1 + 2 = 23 kelas
ALL_LABELS = COMMANDS + [WAKE_WORD, UNKNOWN, SILENCE]


def class_role(word: str) -> str:
    """Kembalikan peran sebuah folder kata di dataset: command / wake / unknown."""
    if word in COMMANDS:
        return "command"
    if word == WAKE_WORD:
        return "wake"
    return "unknown"


# Prototipe ASR pretrained: kosakata bebas, bukan classifier 23 kelas di atas.
COMMAND_PREFIX = "hey slides"
COMMAND_PREFIXES = (COMMAND_PREFIX, "hey slide")
COMMAND_MODES = {"direct": "Direct commands (no wake phrase)", "wake": "Require Hey Slides"}
DEFAULT_COMMAND_MODE = "direct"
MODEL_PROFILES = {
    "light": {"name": "vosk-model-small-en-us-0.15", "size_mb": 40,
              "label": "Light English (40 MB)", "queue_blocks": 12, "max_queue_ms": 500},
    "balanced": {"name": "vosk-model-en-us-0.22-lgraph", "size_mb": 128,
                 "label": "Balanced English (experimental)", "queue_blocks": 48, "max_queue_ms": 1000},
}
WHISPER_LIVE_PROFILE = "whisper-pilot"
WHISPER_FINAL_PROFILE = "whisper-final"
WHISPER_BASE_PRETRAINED_PROFILE = "whisper-base-pretrained"
WHISPER_TINY_PROFILE = "whisper-tiny-comparison"
WHISPER_TINY_PRETRAINED_PROFILE = "whisper-tiny-pretrained"
# Model M2 (experiment only): tiny.en fine-tuned with noise/speed augmentation
# (scripts/finetune_augmented.py). Not offered in the release UI: see DEFAULT_LIVE_MODEL_PROFILE.
WHISPER_TINY_AUG_PROFILE = "whisper-tiny-augmented"
WAV2VEC2_PROFILE = "wav2vec2-comparison"
WAV2VEC2_PRETRAINED_PROFILE = "wav2vec2-pretrained"
WHISPER_LIVE_PROFILES = (
    WHISPER_LIVE_PROFILE, WHISPER_FINAL_PROFILE, WHISPER_BASE_PRETRAINED_PROFILE,
    WHISPER_TINY_PROFILE, WHISPER_TINY_PRETRAINED_PROFILE, WHISPER_TINY_AUG_PROFILE,
)
WAV2VEC2_LIVE_PROFILES = (WAV2VEC2_PROFILE, WAV2VEC2_PRETRAINED_PROFILE)
BUFFERED_LIVE_PROFILES = (*WHISPER_LIVE_PROFILES, *WAV2VEC2_LIVE_PROFILES)
LIVE_MODEL_PROFILES = {
    WHISPER_FINAL_PROFILE: {"name": "whisper-base.en-final-v1",
                            "label": "Whisper Base English (Fine-tuned)",
                            "queue_blocks": 200, "max_queue_ms": 4000},
    WHISPER_BASE_PRETRAINED_PROFILE: {"name": "whisper-base.en-trainable",
                                     "label": "Whisper Base English (Pretrained)",
                                     "queue_blocks": 200, "max_queue_ms": 4000},
    WHISPER_TINY_PROFILE: {"name": "asr-comparison-v1/whisper-tiny.en",
                           "label": "Whisper Tiny English (Fine-tuned)",
                           "queue_blocks": 200, "max_queue_ms": 4000},
    WHISPER_TINY_PRETRAINED_PROFILE: {"name": "whisper-tiny.en-comparison-source",
                                     "label": "Whisper Tiny English (Pretrained)",
                                     "queue_blocks": 200, "max_queue_ms": 4000},
    WHISPER_TINY_AUG_PROFILE: {"name": "asr-local-aug/whisper-tiny.en",
                               "label": "Whisper Tiny English (Fine-tuned + Augmented)",
                               "queue_blocks": 200, "max_queue_ms": 4000},
    WAV2VEC2_PROFILE: {"name": "asr-comparison-v1/wav2vec2-base-960h",
                      "label": "Wav2Vec2 English (Fine-tuned)",
                      "queue_blocks": 200, "max_queue_ms": 4000},
    WAV2VEC2_PRETRAINED_PROFILE: {"name": "wav2vec2-base-960h-comparison-source",
                                 "label": "Wav2Vec2 English (Pretrained)",
                                 "queue_blocks": 200, "max_queue_ms": 4000},
    WHISPER_LIVE_PROFILE: {"name": "whisper-base.en-confirmed-pilot-v2",
                           "label": "Whisper Fine-tuned (Pilot)",
                           "queue_blocks": 200, "max_queue_ms": 4000},
    **MODEL_PROFILES,
}

DEFAULT_MODEL_PROFILE = "light"
# Final model (team decision 2026-12-11): Whisper tiny.en fine-tuned (model M1).
# Same command accuracy as base.en on the test split, ~2x faster, no false actions in a quiet
# room or under background babble (1/20). The augmented models (M2, M3) are experiments only:
# better in loud noise but they turn room sound / background speech into slide commands.
DEFAULT_LIVE_MODEL_PROFILE = WHISPER_TINY_PROFILE
RELEASE_MODEL_PROFILES = (WHISPER_TINY_PROFILE, WHISPER_FINAL_PROFILE, WAV2VEC2_PROFILE)


def live_model_dir(profile):
    return PROJECT_ROOT / "models" / LIVE_MODEL_PROFILES[profile]["name"]


def installed_release_profile():
    """The default release model if its checkpoint is present, else the first one that is."""
    for profile in (DEFAULT_LIVE_MODEL_PROFILE, *RELEASE_MODEL_PROFILES):
        if (live_model_dir(profile) / "model.safetensors").is_file():
            return profile
    return DEFAULT_LIVE_MODEL_PROFILE

# Trailing silence (s) before Vosk finalizes an utterance; commands run only on finals.
# 0.3 s measured best on the 23 Nov 2026 recording (19/20 correct, ~280 ms faster than
# 0.5 s); see report/Latency_Evaluation_2026-11-23.md.
ENDPOINT_SILENCE_OPTIONS = {0.3: "Cepat: jeda 0,3 s (disarankan)", 0.5: "Default Vosk: jeda 0,5 s"}
DEFAULT_ENDPOINT_SILENCE = 0.3


def model_path(profile=DEFAULT_MODEL_PROFILE):
    if profile not in MODEL_PROFILES:
        raise ValueError(f"Unknown ASR profile: {profile}")
    return PROJECT_ROOT / "models" / MODEL_PROFILES[profile]["name"]


MODEL_NAME = MODEL_PROFILES[DEFAULT_MODEL_PROFILE]["name"]
MODEL_DIR = PROJECT_ROOT / "models" / MODEL_NAME
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
USER_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "HeySlides"
LOG_DIR = USER_DATA_DIR / "logs" if getattr(sys, "frozen", False) else PROJECT_ROOT / "logs"
AUDIO_BLOCK_SAMPLES = 400  # 25 ms pada 16 kHz
# Jeda hening (ms) yang menutup satu ucapan pada jalur Whisper/Wav2Vec2.
# Ukur dulu dengan scripts/whisper_latency.py sebelum mengubahnya.
BUFFERED_ENDPOINT_MS = 450
# CPU threads for Whisper/Wav2Vec2 inference. None = half the logical CPUs (4..8), which
# leaves room for audio capture, the UI and PowerPoint. Measured on a Ryzen 7 8845HS
# (plugged in): tiny.en decode 233 ms at 4 threads, 187 ms at 8.
INFERENCE_THREADS = None


def inference_threads():
    if INFERENCE_THREADS:
        return INFERENCE_THREADS
    return max(4, min(8, (os.cpu_count() or 8) // 2))
