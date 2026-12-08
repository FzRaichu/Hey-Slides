# Perbandingan fine-tuning untuk Voice Slide Control

Eksperimen ini membandingkan Whisper base.en, Whisper tiny.en, dan
Wav2Vec2 base-960h. Setiap kandidat diadaptasi dari checkpoint ASR awal
yang ditunjukkan di bawah. Ketiga sesi fine-tuning selesai sebelum
perbandingan pada data test dijalankan. Model default aplikasi tetap
Whisper base.en yang sudah tersedia pada versi demo.

| Kandidat | Checkpoint awal | Parameter yang dilatih |
|---|---|---|
| Whisper base.en | openai/whisper-base.en, revisi 911407f4214e0e1d82085af863093ec0b66f9cd6 | Lapisan decoder terakhir |
| Whisper tiny.en | openai/whisper-tiny.en, revisi 87c7102498dcde7456f24cfd30239ca606ed9063 | Lapisan decoder terakhir |
| Wav2Vec2 base-960h | facebook/wav2vec2-base-960h, revisi 22aad52d435eb6dbaf354bdad9b0da84ce7d6156 | Lapisan encoder terakhir dan head CTC |

Semua model memakai split pembicara yang sama, dengan 174 klip untuk
training, 60 untuk validation, dan 60 untuk test. Klip mencakup 12
perintah bahasa Inggris. Pelatihan berjalan di CPU untuk tiga epoch
dengan AdamW, learning rate 0,00001, batch size 4 dan seed 42.
Checkpoint dipilih berdasarkan loss validation terendah. Loss Whisper dan
Wav2Vec2 dihitung dengan fungsi yang berbeda sehingga besar loss hanya
dibaca untuk mengikuti perkembangan tiap model. Setiap model disimpan
lalu dibuka ulang untuk memeriksa hash parameter yang dilatih.

Penilaian memakai CPU dengan empat threads, satu klip per inferensi dan
tiga klip pemanasan per checkpoint. Model Whisper menggunakan decoding
greedy tanpa sampling dan Wav2Vec2 menggunakan greedy CTC. Semua
transkrip dinilai dengan aturan WER dan parser Direct yang sama. WER
biasa mempertahankan perbedaan penulisan angka, sedangkan WER dengan
normalisasi menyamakan digit slide 0--10 dengan kata bilangannya. Niat
perintah dinilai dari jenis aksi dan nomor tujuan yang diusulkan parser.
Timer hanya mencakup ekstraksi fitur, inferensi, dan decoding teks pada
klip yang sudah dipotong.

## Hasil pada 60 klip uji

| Kandidat | Versi | Perintah benar | WER biasa | WER normalisasi angka | Median CPU | P95 CPU |
|---|---|---:|---:|---:|---:|---:|
| Whisper base.en | Awal | 60/60 | 10,91% | 0,00% | 340,3 ms | 357,7 ms |
| Whisper base.en | Fine-tuned | 60/60 | 0,00% | 0,00% | 341,2 ms | 366,6 ms |
| Whisper tiny.en | Awal | 60/60 | 16,36% | 0,00% | 172,3 ms | 182,5 ms |
| Whisper tiny.en | Fine-tuned | 60/60 | 0,00% | 0,00% | 167,5 ms | 180,5 ms |
| Wav2Vec2 base-960h | Awal | 45/60 | 6,82% | 6,82% | 102,9 ms | 122,0 ms |
| Wav2Vec2 base-960h | Fine-tuned | 4/60 | 80,45% | 80,45% | 103,5 ms | 123,0 ms |

Ketiga kandidat memilih epoch ketiga. Pemeriksaan checkpoint mencatat
4.203.004 nilai bobot yang berubah untuk base.en, 2.365.819 untuk tiny.en,
dan 7.112.438 untuk Wav2Vec2. Bobot terlatih base.en memiliki hash yang
sama dengan eksperimen base.en sebelumnya.

Pada kedua varian Whisper, perbedaan skor WER biasa berasal dari format
angka, misalnya "slide 10" dan "slide ten". Keberhasilan perintah tetap
60/60. Wav2Vec2 paling cepat pada klip uji ini, tetapi fine-tuning dengan
konfigurasi di atas menurunkan keberhasilan perintah. Contoh kesalahan
adalah "GO TO SLIDEFOUR" dan "GOTOSLIDEONE", yang tidak sesuai dengan
format perintah yang diterima parser. Loss validation yang menurun untuk
Wav2Vec2 tidak diikuti peningkatan ketepatan perintah pada test.

## Implikasi untuk model final

Whisper tiny.en hasil fine-tuning menjadi kandidat utama untuk uji live.
Pada data ini, keberhasilan perintah dan WER-nya sama dengan base.en
hasil fine-tuning, sementara median pemrosesan sekitar 51% lebih rendah.
Angka 167,5 ms meliputi pemrosesan klip setelah tersedia. Profil
mikrofon masih menggunakan jendela hening sekitar 450 ms untuk menutup
ucapan, sehingga pemenuhan target 200 ms untuk pengenalan live perlu
diukur tersendiri.

Pada replay melalui buffer, recognizer, parser, dan demo deck aplikasi,
kedua Whisper menggerakkan slide ke tujuan yang benar pada tiga kasus
perintah: satu klip rekaman "go to slide four" dan dua contoh sintetis
next/previous. Wav2Vec2 berhasil pada dua kasus sintetis, sedangkan klip
slide four tetap di slide asal. Ketiga model menjaga slide tetap pada
tempatnya untuk tiga contoh ucapan sintetis tanpa perintah: kalimat
biasa, penyebutan "next slide" di tengah kalimat, dan larangan pindah
slide. Ini pemeriksaan software kecil. Semua 60 klip pada tabel berasal
dari satu pembicara uji dan berisi perintah. Tingkat aksi salah dan
kecepatan pada presentasi langsung masih perlu diukur dengan pembicara
baru dan kondisi tenang serta bising.

Untuk membandingkan lewat mikrofon, buka Start Prototype dan pilih profil
di Settings. Whisper Base English, Whisper Tiny English, dan Wav2Vec2
English masing-masing tersedia sebagai Pretrained dan Fine-tuned.
Profil default adalah Whisper Base English (Fine-tuned). Klik Stop
sebelum mengganti profil, lalu Start listening. Gunakan mode Direct,
mikrofon, dan deck yang sama untuk semua kandidat.

## Menjalankan ulang

Gunakan manifest final lokal pada dataset/prepared-v2/metadata-final.csv
dan checkpoint awal berikut di dalam folder models/.

| Folder checkpoint awal | Isi |
|---|---|
| whisper-base.en-trainable | Checkpoint ASR resmi base.en yang digunakan pada eksperimen sebelumnya |
| whisper-tiny.en-comparison-source | Checkpoint resmi tiny.en pada revisi di atas |
| wav2vec2-base-960h-comparison-source | Checkpoint resmi Wav2Vec2 pada revisi di atas |

Setiap folder perlu berisi model.safetensors serta file konfigurasi dan
tokenizer dari repositori model. Untuk tiny.en dan Wav2Vec2, simpan
upstream.json dengan field repo dan revision sesuai tabel. Repo
Hugging Face dan revisi dipakai sebagai identitas sumber, sedangkan
SHA-256 bobot disimpan saat eksperimen.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.compare_finetuned_asr train --output models/asr-comparison-replay
.\.venv\Scripts\python.exe -m scripts.compare_finetuned_asr compare --output models/asr-comparison-replay
~~~

Training membentuk satu folder per kandidat. Tahap compare memeriksa
perubahan bobot, hash checkpoint, dan manifest untuk semua kandidat
sebelum membuka klip test untuk dinilai. Ringkasan training dan
perbandingan per klip tersimpan di folder output lokal. Rekaman dan bobot
model dikecualikan dari Git.
