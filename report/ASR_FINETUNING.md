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
## Hasil audit lokal

Terdapat 108 file sumber dengan total 772,47 detik. Semua bersample rate 48 kHz. WAV adalah PCM16 stereo. M4A berisi AAC, mono untuk Garren dan stereo untuk Kaye. Setelah konversi dan segmentasi, ada 303 kandidat WAV dengan total 552,11 detik. Format keluaran, hash sumber, batas potongan, dan tidak adanya salinan identik antar split sudah diperiksa.

| Speaker | Sumber | Kandidat | Cocok otomatis | Perlu review | Split |
| --- | ---: | ---: | ---: | ---: | --- |
| Daryl | 12 | 52 | 17 | 35 | Train |
| Dean | 60 | 60 | 17 | 43 | Validation |
| Ferciano | 12 | 61 | 28 | 33 | Train |
| Garren | 12 | 65 | 19 | 46 | Test |
| Kaye | 12 | 65 | 25 | 40 | Train |
| Total | 108 | 303 | 106 | 197 | |

Ada 15 sumber dengan jumlah rentang suara berbeda dari jumlah yang diharapkan. Jumlah rentang bukan hitungan pasti pengucapan. Hasil lokal di dataset/prepared-v1 memuat review_sources.csv untuk sumber, review_sources_context.csv untuk transkripsi otomatis satu file utuh pada kasus tersebut, dan review_queue.csv untuk potongan yang tertahan. Alasan dapat bertumpang tindih: 86 hipotesis tidak cocok, 74 kandidat berasal dari sumber yang jumlah rentangnya berbeda, 57 dekat batas sumber, 24 berpotensi clipping, dan 1 di luar batas durasi. Seluruh kandidat tersimpan. Belum ada label yang dikonfirmasi untuk eksperimen final.

Daryl/next.wav dan Daryl/previous.wav masing-masing menunjukkan satu perintah menurut pemeriksaan rentang dan transkripsi utuh. Untuk Ferciano/8.wav kedua pemeriksaan menunjukkan kemungkinan enam pengulangan. Pada Dean/GoToSlide1(4) .wav, detektor memisah dua bagian tetapi transkripsi utuh menghasilkan satu perintah. Kasus tersebut perlu didengarkan atau dikonfirmasi oleh perekam.

## Baseline provisional

Kedua profil Vosk pretrained diuji pada 19 potongan Garren yang cocok otomatis, mencakup enam jenis perintah dan 58 kata referensi. Hash manifest dan hash audio cocok antar percobaan. Untuk Light maupun Balanced, mode transkripsi umum menghasilkan 2 kesalahan kata (WER 3,45%) dan 17/19 proposal aksi yang benar (89,47%). Decoder grammar menghasilkan WER 0/58 dan 19/19 proposal aksi yang benar. Semua proposal yang benar di subset ini selesai saat EOF. Clip dipotong dekat ucapan sehingga hasil EOF ini belum menunjukkan hasil live. Potongan yang tertahan dan kelas perintah lain tidak tercakup, sehingga seleksi kandidat dapat membuat angka terlihat lebih baik. Kedua profil masih pretrained dan skor tersebut tidak mengukur manfaat fine-tuning.

File rinci lokal adalah baseline-light-provisional.json dan baseline-balanced-provisional.json. Skrip evaluasi memakai label yang dikonfirmasi secara default. Agar hasil berikutnya bisa diperbandingkan, ulangi baseline untuk manifest test final setelah review dan jalankan model fine-tuned dengan opsi --model pada manifest tersebut tanpa mengubah parameter decoder.

### Versi audit

Audit ini menggunakan PyAV 19.0.1 dan faster-whisper 1.2.1. Model audit lokal adalah Systran/faster-whisper-base.en, revisi 3d3d5dee26484f91867d81cb899cfcf72b96be6c. Parameter segmentasi disimpan di scripts/prepare_finetuning_audio.py.

## Revisi setelah konfirmasi anggota

Manifest aktif ada di dataset/prepared-v2. Daryl/next.wav dan Daryl/previous.wav disimpan masing-masing sebagai satu pengucapan. Dean/GoToSlide1(4) .wav tetap utuh sebagai satu pengucapan, walau VAD menemukan dua bagian suara. Ferciano/8.wav dan Kaye/Slide 1.m4a masing-masing menghasilkan enam potongan. Semua 12 sumber Garren dan 11 sumber Kaye lainnya masing-masing menghasilkan lima potongan. Parameter untuk sepuluh sumber yang dipotong ulang dicatat dalam skrip; parameter dipilih dari batas audio dan jumlah pengucapan yang dikonfirmasi, tanpa memakai skor baseline Vosk.

Dari 108 sumber, terdapat 294 kandidat (151 cocok otomatis, 143 perlu review). Semua jumlah per sumber sesuai daftar pengucapan. Antrean review yang baru mencakup perbedaan transkripsi, potongan dekat awal/akhir sumber, dan kemungkinan clipping. Konfirmasi jumlah pengucapan tidak mengisi label transkrip. Baseline provisional di atas menggunakan prepared-v1 dan tidak berlaku untuk prepared-v2.

Untuk membuat prepared-v2 dari hasil audit awal, jalankan:

    .venv/Scripts/python.exe -m scripts.prepare_finetuning_audio --reuse-from dataset/prepared-v1 --out dataset/prepared-v2

Tanpa opsi --reuse-from, semua sumber diproses ulang. Pada audit revisi, hash 108 sumber, format WAV 294 potongan, serta penetapan split per speaker diperiksa.

## Pilot fine-tuning Whisper pada label terkonfirmasi

Empat potongan mendapat konfirmasi manusia. Tiga potongan Kaye untuk training, yaitu Previous slide pada 0,524 dan 5,644 detik serta Slide 7 pada 0,000 detik. Satu potongan Garren untuk test, yaitu go_to_slide_4 pada 0,000 detik. Simpan label tersebut dalam metadata-confirmed.csv di dataset/prepared-v2. Pembicara, file sumber, dan hash audio diperiksa agar tidak tumpang tindih antar split. Belum ada potongan validation yang terkonfirmasi.

Kaldi untuk Vosk Light belum siap. Pilot ini memakai checkpoint alternatif Whisper base.en agar pembaruan bobot pretrained bisa diuji secara lokal. Gunakan checkpoint resmi openai/whisper-base.en revision 911407f4214e0e1d82085af863093ec0b66f9cd6 dan salin ke models/whisper-base.en-trainable. SHA-256 model.safetensors adalah d4dd5542fd6a1d35639e21384238f3bfe6c557c849d392b5905d33ee29e71db5. Lingkungan pilot memakai PyTorch CPU 2.7.1 dan Transformers 4.51.3.

    .venv/Scripts/python.exe -m scripts.finetune_whisper_pilot dataset/prepared-v2/metadata-confirmed.csv --out models/whisper-base.en-confirmed-pilot-v2

Skrip menjalankan enam langkah AdamW dengan learning rate 1e-5 pada layer decoder terakhir. Layer lain dibekukan. Semua pengaturan tetap sebelum pengujian. Audio test hanya dipakai untuk skor baseline dan hasil akhir, dan tidak pernah masuk optimizer. Skrip menyimpan loss, hash bobot dan manifest, jumlah nilai parameter yang berubah, serta keluaran model pada test di pilot-results.json. Satu contoh test tidak cukup untuk menilai peningkatan, generalisasi, atau kesiapan demo. Whisper memerlukan jalur inference berbeda dari aplikasi Vosk saat ini.

Pilot selesai dan checkpoint v2 berhasil dibuka ulang. Hash parameter terlatih setelah reload sama dengan hash setelah training. Sebanyak 4.202.971 nilai parameter berubah. Pada satu contoh test Garren, baik Whisper pretrained maupun hasil fine-tuning menghasilkan "Go to slide four.", WER 0%, dan 1/1 proposal aksi benar. Tidak terlihat perubahan skor pada contoh ini. Hasil ini membuktikan mekanisme training berjalan dan checkpoint dapat dipakai untuk decode offline. Integrasi live dan evaluasi final menunggu cakupan label yang lebih luas. Aplikasi tetap memakai Vosk.

Checkpoint, audio, dan hasil per klip tersimpan lokal. Sumber checkpoint: [OpenAI Whisper base.en](https://huggingface.co/openai/whisper-base.en).

## Uji lewat mikrofon di branch eksperimen

Jalankan aplikasi dengan perintah berikut dari folder voice-slide.

    .venv/Scripts/python.exe -m app.main

Di Settings pilih Whisper Fine-tuned (Pilot) dan Direct commands, lalu kembali ke Demo slides dan tekan Start Listening. Ucapkan perintah bahasa Inggris dan beri jeda kira-kira satu detik setelah tiap ucapan. Profil memakai checkpoint lokal models/whisper-base.en-confirmed-pilot-v2 serta PyTorch, Transformers, dan faster-whisper di virtual environment. Light English tetap menjadi profil awal dan Command assist berlaku untuk Vosk.

Whisper menunggu akhir ucapan lalu mengirim teks final ke parser yang sama. Uji otomatis dengan WAV Garren sebagai pengganti input mikrofon mengarahkan deck demo ke slide 4. Hasil ini belum mengukur latensi dari mikrofon fisik atau risiko salah aksi pada percakapan biasa. Mulailah dengan deck demo agar bisa membandingkan teks dan posisi slide sebelum menguji presentasi PowerPoint.
