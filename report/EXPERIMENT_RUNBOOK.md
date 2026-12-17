# Runbook eksperimen (dijalankan di laptop yang punya model)

Branch `feature/whisper-partials` (dibuat dari `review/windows-release`) menambahkan:

1. **Partial transcription** di jalur Whisper/Wav2Vec2: teks sementara muncul tiap ±400 ms
   selama bicara (baris "Hearing" di UI). Slide tetap hanya bergerak dari hasil final.
2. **Pengukur latency end-to-end** (`scripts/whisper_latency.py`) dan log `end_to_end_ms`
   di setiap aksi slide.
3. **Eksperimen kondisi** (`scripts/robustness_experiment.py`): noise, kecepatan, kualitas
   telepon, dan tes salah pemicu dengan kalimat biasa.

Semua perintah dijalankan dari folder repo dengan `.venv` yang sudah berisi torch +
transformers + faster-whisper, dan folder `models/` + `dataset/prepared-v2/` seperti biasa.

## 0. Ambil branch

```powershell
git fetch <path-ke>\hey-slides-whisper-partials.bundle feature/whisper-partials:feature/whisper-partials
git switch feature/whisper-partials
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

## 1. Siapkan audio eksperimen (±5 detik, tanpa model)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\make_noncommand_tts.ps1
.\.venv\Scripts\python.exe -m scripts.robustness_experiment make --noncommand-dir dataset/noncommand-tts
```

Hasil: `dataset/robustness-v1/` berisi 60 klip test × 10 kondisi + 20 kalimat non-perintah.
Seed tetap (42), jadi hasilnya sama di laptop mana pun.
Opsional: rekam 1–2 menit suara ruangan/kantin (WAV 16 kHz mono) lalu tambahkan
`--noise-wav path\room.wav` untuk kondisi `room-snr*`.

## 2. Jalankan evaluasi kondisi (±10–20 menit di CPU)

```powershell
.\.venv\Scripts\python.exe -m scripts.robustness_experiment evaluate --set dataset/robustness-v1
```

Default menilai `tiny-pretrained`, `tiny-finetuned`, `base-pretrained`, `base-finetuned`
(folder yang tidak ada dilewati). Hasil:
- `dataset/robustness-v1/robustness-results.md` → tabel siap tempel + contoh error
- `dataset/robustness-v1/robustness-results.json` → semua klip (untuk error analysis)

Catatan: evaluasi ini memakai jalur aplikasi (`LiveWhisper`, termasuk VAD), jadi angka
`clean` bisa sedikit beda dari tabel `ASR_MODEL_COMPARISON.md`. Itu wajar; tulis keduanya.

## 3. Ukur latency (±3–5 menit per model)

```powershell
.\.venv\Scripts\python.exe -m scripts.whisper_latency replay --model tiny-finetuned
.\.venv\Scripts\python.exe -m scripts.whisper_latency replay --model base-finetuned
```

Klip test diputar dengan kecepatan mikrofon asli, untuk jeda akhir ucapan 450, 300, dan 250 ms.
Yang dicatat:
- **end-to-end**: akhir ucapan → teks final siap (yang dirasakan presenter)
- **first partial**: awal ucapan → teks sementara pertama muncul
- **perintah benar**: memastikan jeda yang lebih pendek tidak memotong perintah

Hasil: `dataset/latency-tiny-finetuned.json`, `dataset/latency-base-finetuned.json`.
Jangan ganti `BUFFERED_ENDPOINT_MS` di `app/config.py` sebelum melihat hasil ini.

Saat user testing, latency live juga tercatat di log aplikasi. Ringkasannya:

```powershell
.\.venv\Scripts\python.exe -m scripts.whisper_latency logs
```

## 4. Yang dikirim balik

Folder/berkas ini saja (tanpa audio):
- `dataset/robustness-v1/robustness-results.md` dan `.json`
- `dataset/latency-*.json`

## Cara melaporkan (jujur)

- Kondisi noise/kecepatan/telepon adalah **simulasi** dari rekaman test, bukan rekaman ulang.
- Kalimat non-perintah adalah **TTS Windows**, bukan suara manusia.
- Pisahkan dua angka latency: *waktu proses model* vs *end-to-end* (termasuk jeda akhir ucapan).
- Test tetap 1 pembicara (Garren); kondisi pembicara baru datang dari user testing.
