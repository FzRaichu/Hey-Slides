# Voice Slide Control — eksperimen fine-tuning ASR

Rekaman anggota dan hasil per klip disimpan di folder lokal `dataset/`. Gunakan Python dari virtual environment project. Format keluaran adalah WAV PCM16 mono 16 kHz. Persiapan tidak memodifikasi audio asli dan menolak memakai folder keluaran yang sudah ada.

```powershell
.venv/Scripts/python.exe -m scripts.prepare_finetuning_audio --out dataset/prepared-v1
```

Di folder hasil, `sources.csv` memuat format, durasi, sidik SHA-256, dan jumlah rentang suara per sumber. `metadata.csv` menghubungkan setiap kandidat dengan lokasi WAV, pembicara, klip sumber, batas waktu, dan status review. Nama sumber menjadi `intended_transcript`, yaitu teks perintah yang direncanakan. Whisper base.en lokal memberi hipotesis independen tanpa grammar, hotword, atau prompt teks. Kolom `transcript` adalah referensi yang diisi sesudah didengarkan. `auto_match` menunjukkan kecocokan otomatis dan `needs_review` menunjukkan perlunya pemeriksaan ulang. Untuk menerima baris, isi `transcript` dengan ucapan aktual dan jadikan status `confirmed`. Gunakan `rejected` jika potongan tidak layak. Tinjau sumber yang jumlah rentang suaranya berbeda, karena audio yang kurang terdeteksi bisa berada di luar potongan.

Pembagian memakai seluruh speaker. Training menggunakan Daryl, Ferciano, dan Kaye. Validation menggunakan Dean. Testing menggunakan Garren. Seluruh turunan satu sumber mengikuti speaker sumber. Uji generalisasi hanya mencakup satu pembicara. Untuk pengujian tambahan atas speaker training perlu sesi baru yang ditahan dari training; data sama sesi belum mencukupi untuk klaim tersebut. Tetapkan label serta manifest sebelum perbandingan final dan gunakan validation untuk keputusan model.

Model baseline adalah `vosk-model-small-en-us-0.15`. Jalankan pembanding setelah label test diverifikasi. Opsi `--provisional` memungkinkan pemeriksaan awal atas kandidat yang cocok otomatis. Simpan hasil provisional sebagai eksperimen terpisah.

```powershell
.venv/Scripts/python.exe -m scripts.evaluate_finetuning_audio dataset/prepared-v1/metadata.csv --split test --out dataset/prepared-v1/baseline-final.json
```

Evaluasi memakai blok audio dan decoder Vosk dari aplikasi, mode direct, tanpa membuka mikrofon atau mengeksekusi PowerPoint. Ia menghitung WER serta proposal aksi dan tujuan slide yang cocok, dengan kolom terpisah untuk perintah yang selesai sebelum EOF. Hasil tidak mengukur latensi live atau aksi palsu pada presentasi biasa. Dataset saat ini memuat perintah saja. Parser dan grammar menerima perintah untuk slide 1–10, sedangkan deck demo bawaan berisi lima slide. Uji aksi ujung ke ujung untuk slide 6–10 perlu deck PowerPoint dengan minimal sepuluh slide.

## Kelayakan Vosk

- Profil Light `0.15` memiliki `am/final.mdl` dan ekstraktor i-vector, tetapi paket lokal tidak memiliki `am/tree`, simbol fonem, atau leksikon pelatihan yang kompatibel. Resep transfer resmi Kaldi yang diperiksa meminta tree, daftar fonem, leksikon, konfigurasi MFCC, model sumber, dan komponen i-vector yang cocok. Belum ditemukan paket pelatihan resmi untuk checkpoint Light yang persis ini. [Resep transfer Kaldi](https://github.com/kaldi-asr/kaldi/blob/master/egs/rm/s5/local/chain/tuning/run_tdnn_wsj_rm_1c.sh)
- Profil Balanced `0.22-lgraph` sudah ada di project serta memiliki tree, simbol fonem, dan graph dinamis. Vosk menyediakan paket kompilasi resmi 0.22 yang bisa diperiksa untuk bahan tambahan. Indeks ZIP resmi menunjukkan CRC32 dan ukuran yang sama untuk model akustik, tree, dan ekstraktor i-vector dengan berkas lokal Balanced. Ini mendukung penggunaan Balanced sebagai checkpoint, tetapi pemetaan fonem perlu dicek karena salinan phones.txt berbeda ukuran dan CRC32. Leksikon/alignment untuk audio baru dan lingkungan training masih harus disiapkan. Jika dipakai, profil Balanced asal harus menjadi pasangan baseline sebelum/sesudah. Profil Light masih dapat dilaporkan sebagai model aplikasi saat ini. [Panduan kompilasi Vosk](https://alphacephei.com/vosk/lm)
- Ubuntu WSL 2 mendeteksi RTX 5050 dengan 8 GB VRAM. Pemeriksaan awal tidak menemukan `nnet3-am-info` atau `nnet3-chain-train` di PATH. Server Docker Desktop belum berjalan saat diperiksa. GPU yang terlihat belum membuktikan training Kaldi dapat dijalankan.
- Jalur yang memenuhi syarat adalah melanjutkan pelatihan jaringan acoustic dari bobot pretrained dengan audio bertranskrip. Ubah bobot dengan optimizer, simpan resep, log training dan identitas input/output, lalu periksa nilai tensor sebelum/sesudah. Grammar hanya membatasi hipotesis saat decoding. Pelatihan dari awal juga merupakan eksperimen berbeda. [Adaptasi Vosk](https://alphacephei.com/vosk/adaptation)
- Opsi jika jalur Kaldi belum siap adalah fine-tune checkpoint trainable `openai/whisper-base.en` dengan Transformers. Checkpoint Faster Whisper yang tersedia lokal dipakai untuk inference. Penggantian mesin pengenalan untuk penggunaan live memerlukan pemotongan ucapan, pengujian latensi, dan evaluasi aksi palsu baru. [Checkpoint Whisper base.en](https://huggingface.co/openai/whisper-base.en), [panduan fine-tuning Whisper](https://huggingface.co/blog/fine-tune-whisper)

## Integrasi dan MFCC

Jalankan prototipe dengan `.venv/Scripts/python.exe -m app.main`. MFCC manual saat ini menghasilkan panel heatmap, ekspor fitur, dan telemetri yang juga membawa level mikrofon. Jika dihapus, panel dan ekspor perlu dilepas, level mikrofon tetap perlu dihitung dari PCM, dan pengujian UI perlu disesuaikan. Ekstraksi internal Kaldi merupakan bagian dari model Vosk.

Alur eksperimen adalah `rekaman sumber → audit format dan potongan → verifikasi teks → split per speaker → model pretrained dan training → evaluasi test yang sama → profil model opsional bila kompatibel`. Alur live saat ini adalah `mikrofon → PCM → Vosk → hasil final → parser → navigasi deck atau PowerPoint`.
