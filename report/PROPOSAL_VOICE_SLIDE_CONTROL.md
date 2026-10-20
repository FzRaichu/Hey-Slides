# Final Project Proposal Speech Recognition

**Voice Slide Control**

Sistem Navigasi Slide Presentasi Menggunakan Perintah Suara

COMP6822001 Speech Recognition

BINUS University

Class LF01

DARYL RAFAEL WIGUNA — 2802409602

DEAN AMADEUS — 2802448105

FERCIANO WIRAWAN — 2802448010

GARREN TANAVARO — 2802516182

KELVIN YOHANES JUSTINUS — 2802447576

2026

## Background

Dalam kegiatan presentasi, pembicara perlu menjelaskan materi sekaligus mengatur perpindahan slide. Kondisi ini dapat menjadi kendala ketika presenter sedang memperagakan alat, menulis di papan tulis, atau berada jauh dari laptop. Presenter terkadang membutuhkan bantuan orang lain yang hanya bertugas memindahkan slide. Penggunaan operator tambahan memerlukan koordinasi dan dapat menyebabkan slide berpindah terlalu cepat, terlambat, atau tidak sesuai dengan penjelasan.

Speech recognition memungkinkan ucapan diubah menjadi teks yang dapat diproses oleh aplikasi. Teknologi ini dapat digunakan untuk mengenali perintah navigasi sehingga presenter dapat mengendalikan slide secara mandiri. Namun, perbedaan pengucapan dan kecepatan bicara dapat menyebabkan kata tidak dikenali atau menghasilkan perintah yang keliru. Oleh karena itu, diperlukan pengenalan suara dan pemeriksaan perintah yang sesuai dengan kebutuhan presentasi.

## Project Objectives

Kami mengusulkan **Voice Slide Control**, yaitu aplikasi yang membantu presenter mengendalikan slide melalui perintah suara dan menampilkan hasil pengenalan ucapan sebagai teks. Aplikasi ditujukan bagi asisten laboratorium, mahasiswa presenter, dan dosen agar dapat menyampaikan materi tanpa bergantung pada operator tambahan.

Prototipe akan berjalan secara lokal pada laptop Windows dengan PowerPoint. Fungsi awal dibatasi pada perintah bahasa Inggris untuk berpindah ke slide berikutnya, slide sebelumnya, dan nomor slide 1 sampai 10. Perintah diberikan langsung tanpa wake word atau tombol yang harus ditahan. Antarmuka menyediakan tombol mulai dan berhenti mendengarkan, transkripsi, posisi slide, serta riwayat aksi. Penyuntingan slide dan dukungan bahasa Indonesia belum termasuk dalam ruang lingkup proposal ini.

## Dataset

### Dataset Source

Kami merencanakan penggunaan **LibriSpeech ASR Corpus** dari OpenSLR untuk mengevaluasi hasil transkripsi. Dataset ini berasal dari pembacaan audiobook berbahasa Inggris dalam proyek LibriVox. Keseluruhan korpus memiliki sekitar 1.000 jam audio dengan sampling rate 16 kHz dan lisensi CC BY 4.0. Dalam proyek ini, kami hanya akan mengambil **100 klip dari sedikitnya lima pembicara pada subset test-clean**.

Isi data yang digunakan meliputi:

- **Audio recordings:** potongan rekaman ucapan berbahasa Inggris.
- **Reference transcripts:** teks yang sesuai dengan rekaman untuk membandingkan hasil pengenalan kata.
- **Speaker and chapter identifiers:** identitas pembicara dan bab untuk mengelompokkan serta menelusuri setiap klip.

Dataset dipilih karena menyediakan pasangan audio dan teks, sehingga kesalahan pengenalan dapat dihitung. Klip ditetapkan sebelum evaluasi dan tidak digunakan untuk menyetel konfigurasi. Penggunaannya berfokus pada pengujian model pretrained, bukan pelatihan ulang. Karena isinya berupa bacaan audiobook, pengujian perintah presentasi tetap dilakukan secara terpisah.

[LibriSpeech ASR Corpus pada OpenSLR](https://www.openslr.org/12)

### User Test Data

Kami akan melibatkan **3 asisten laboratorium, 1 mahasiswa, dan 1 dosen**. Setiap penguji akan membaca satu paragraf bahasa Inggris, lima belas perintah navigasi dengan lima percobaan per jenis aksi, dan beberapa kalimat bukan perintah. Contoh kalimat bukan perintah adalah “The next slide contains our results”. Rekaman akan disimpan dengan persetujuan penguji dan identitas disamarkan sebagai U1 sampai U5. Transkrip referensi mengikuti ucapan sebenarnya, termasuk kata yang berubah atau diulang.

## Methodology

### Data Preparation

- Menyiapkan klip LibriSpeech beserta transkrip referensi dan skrip pengujian pengguna.
- Memeriksa durasi, kelengkapan transkrip, serta kualitas audio sebelum pengujian.
- Menyiapkan presentasi uji dengan nomor slide dan urutan perintah yang telah ditentukan.

### Audio Preprocessing

- Menggunakan audio mikrofon mono dengan sampling rate 16 kHz.
- Mengirim audio secara bertahap melalui antrean pemrosesan selama pengguna berbicara.
- Memeriksa pilihan mikrofon dan kualitas input agar suara tidak terlalu kecil atau terpotong.

### Speech Recognition

- Menggunakan model pretrained **Vosk English vosk-model-small-en-us-0.15** untuk inferensi lokal. Pelatihan model baru belum termasuk dalam proposal ini.
- Menjalankan satu model dengan decoder umum untuk transkripsi dan decoder kosakata terbatas untuk kandidat perintah.
- Menampilkan hasil pengenalan sebagai teks dan menggunakan hasil final untuk pemeriksaan aksi.

[Daftar model Vosk](https://alphacephei.com/vosk/models)

### Manual MFCC Extraction

- Menghitung MFCC secara manual melalui framing, Hamming window, FFT, Mel filter bank, log energi, dan DCT.
- Menampilkan hasil sebagai heatmap dan nilai fitur untuk mengamati karakteristik audio.
- Menggunakan MFCC manual sebagai analisis terpisah pada rancangan saat ini. Fitur tersebut belum menjadi input Vosk atau menghasilkan perintah; kesesuaiannya dengan arahan dosen masih perlu dipastikan.

### Command Recognition and Slide Control

- Menerima **Next slide** atau **Next slides** untuk maju satu slide.
- Menerima **Previous slide** atau **Previous slides** untuk mundur satu slide.
- Menerima **Go to slide** atau **Go to slides** diikuti one sampai ten atau angka 1 sampai 10, misalnya “Go to slide seven”.
- Memeriksa pola perintah lengkap, skor pengenalan, nomor tujuan, dan kejadian berulang sebelum menjalankan aksi. Teks sementara tidak menggerakkan slide.
- Membaca kembali posisi slide dari PowerPoint dan menampilkan riwayat aksi agar hasil navigasi dapat diperiksa.

## Testing and Evaluation

Pengujian akan dilakukan pada lima pengguna dengan skrip yang sama, pada kecepatan bicara normal dan lebih cepat. Salah satu penguji pada kecepatan normal digunakan sebagai acuan awal. Kami akan mengamati perbedaan hasil antar-pembicara serta membandingkan kedua kecepatan pada orang yang sama. Mikrofon, jarak, lingkungan, dan konfigurasi model dijaga sama sejauh memungkinkan. Setiap sesi dimulai dari slide satu dengan urutan perintah dan tujuan yang telah ditetapkan.

Metrik yang digunakan adalah:

- **Word Error Rate atau WER:** kesalahan substitusi, penghapusan, dan penambahan kata dibandingkan transkrip referensi, dengan rumus WER = (S + D + I) / N × 100%. WER transkripsi umum dan kandidat perintah dilaporkan terpisah.
- **Command success rate:** persentase perintah yang menghasilkan aksi dan nomor slide akhir sesuai tujuan.
- **False reject rate:** persentase perintah valid yang tidak menghasilkan aksi.
- **Unintended actions:** jumlah aksi ketika pengguna tidak memberikan perintah, disertai durasi pengamatan.
- **Real Time Factor atau RTF:** waktu pemrosesan dibagi durasi audio sebagai indikator kecepatan pemrosesan; hasil pengujian berkas tidak langsung mewakili responsivitas antarmuka.
- **User feedback:** skor 1 sampai 5 dan komentar mengenai kemudahan, kejelasan keluaran, responsivitas, serta kepuasan.

Normalisasi huruf, tanda baca, dan angka diterapkan sama pada referensi dan keluaran. Hasil LibriSpeech dilaporkan terpisah dari rekaman pengguna. Kesalahan kata, perintah yang perlu diulang, dan perpindahan slide yang salah akan dianalisis bersama komentar pengguna sebagai dasar pengembangan berikutnya.

## Risks and Mitigation

- **Speech recognition errors:** ucapan dapat berubah menjadi kata lain atau tidak dikenali. Mitigasinya adalah memeriksa mikrofon dan kualitas rekaman, menggunakan decoder perintah terfokus, serta menganalisis kata yang sering tertukar.
- **Incorrect slide actions:** hasil pengenalan dapat memicu aksi atau nomor slide yang tidak sesuai. Mitigasinya adalah memeriksa perintah lengkap dan tujuan, mencegah pemrosesan kejadian yang sama, serta menampilkan posisi slide dan riwayat aksi.
- **Unintended or delayed actions:** ucapan biasa atau audio yang tertinggal dapat memicu navigasi. Mitigasinya adalah menguji kalimat bukan perintah, membatasi antrean, dan menolak aksi setelah sesi dihentikan melalui tombol Stop.

Kesalahan pengenalan telah ditemukan pada eksplorasi prototipe. Risiko navigasi lainnya tetap menjadi kasus yang perlu diuji, bukan seluruhnya dinyatakan telah terjadi pada pengguna.

## References

- FINAL_PROJECT_Speech_Recognition_CASE, ketentuan model lokal, pengujian pengguna, dan evaluasi sistem.
- [LibriSpeech ASR Corpus](https://www.openslr.org/12)
- [Vosk Models](https://alphacephei.com/vosk/models)
