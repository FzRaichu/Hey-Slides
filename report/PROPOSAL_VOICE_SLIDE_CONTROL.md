# Proposal Final Project Speech Recognition

**Voice Slide Control**

Sistem Navigasi Slide Presentasi Menggunakan Perintah Suara

COMP6822001 Speech Recognition

BINUS University

Kelas LF01

DARYL RAFAEL WIGUNA — 2802409602

DEAN AMADEUS — 2802448105

FERCIANO WIRAWAN — 2802448010

GARREN TANAVARO — 2802516182

KELVIN YOHANES JUSTINUS — 2802447576

Tahun 2026

## Ringkasan

Voice Slide Control adalah aplikasi speech recognition real-time yang memungkinkan presenter mengendalikan slide presentasi menggunakan perintah suara, tanpa menyentuh perangkat apa pun. Seluruh pengenalan suara berjalan **lokal di laptop presenter**, tanpa koneksi internet dan tanpa layanan speech recognition eksternal.

## Latar Belakang

Penggunaan slide dalam kegiatan pembelajaran dan presentasi membantu pembicara menyampaikan materi secara terstruktur. Dalam pelaksanaannya, presenter perlu menjelaskan materi sekaligus mengatur perpindahan slide. Kondisi ini dapat menjadi kendala ketika presenter sedang memperagakan alat, menulis di papan tulis, atau berada jauh dari laptop. Presenter harus kembali ke perangkat untuk memindahkan slide sehingga alur penjelasan dapat terputus.

Untuk mengatasi kondisi tersebut, presenter terkadang membutuhkan bantuan orang lain yang bertugas memindahkan slide. Namun, penggunaan operator tambahan memerlukan koordinasi antara pembicara dan operator. Jika arahan kurang jelas, slide dapat berpindah terlalu cepat, terlambat, atau tidak sesuai dengan materi yang sedang dijelaskan. Oleh karena itu, dibutuhkan sebuah sistem yang memungkinkan presenter mengendalikan slide secara mandiri melalui perintah suara, sehingga ketergantungan pada orang tambahan dapat dikurangi.

Dalam bidang komputer, speech recognition digunakan untuk mengubah ucapan menjadi teks yang dapat diproses oleh sistem. Teknologi ini dapat dimanfaatkan untuk mengenali perintah seperti “Next slide”, “Previous slide”, dan “Go to slide seven”. Teks hasil pengenalan kemudian diperiksa untuk menentukan apakah ucapan tersebut merupakan perintah navigasi atau bagian dari penjelasan biasa. Tantangan dalam proses ini adalah adanya perbedaan pengucapan dan kecepatan bicara yang dapat menyebabkan kata tidak dikenali atau menghasilkan perintah yang tidak sesuai.

Berdasarkan permasalahan tersebut, kami mengusulkan Voice Slide Control sebagai aplikasi navigasi slide berbasis pengenalan suara yang berjalan secara lokal. Proyek ini akan berfokus pada pengenalan tiga jenis perintah dasar, tampilan transkripsi, dan pemeriksaan hasil navigasi. Melalui pengujian pada pembicara dan kecepatan bicara yang berbeda, kami akan mengevaluasi kemampuan sistem dalam menerima perintah serta mengidentifikasi kesalahan yang perlu diperbaiki.

## Tujuan dan Ruang Lingkup

Proyek ini bertujuan untuk membantu presenter memindahkan slide menggunakan suara, menampilkan hasil pengenalan ucapan, dan mengevaluasi kesesuaian antara perintah yang diberikan dengan aksi yang dijalankan. Prototipe awal digunakan pada laptop Windows dengan PowerPoint dan menerima ucapan dari satu pembicara utama pada satu waktu.

Ruang lingkup proposal dibatasi pada perintah bahasa Inggris untuk berpindah ke slide berikutnya, slide sebelumnya, dan nomor slide 1 sampai 10. Perintah diberikan secara langsung tanpa wake word atau tombol yang harus ditahan. Fitur penyuntingan slide, laser pointer, kendali animasi, dan pengenalan bahasa Indonesia belum termasuk dalam ruang lingkup ini.

## Target Pengguna

Target pengguna aplikasi ini adalah asisten laboratorium, mahasiswa presenter, dan dosen. Asisten laboratorium dapat menggunakan aplikasi ketika menjelaskan praktikum sambil memperagakan alat. Mahasiswa dapat menggunakannya untuk presentasi tugas atau demonstrasi proyek, sedangkan dosen dapat memanfaatkannya saat mengajar sambil menulis atau bergerak di ruang kelas.

Untuk pengujian pengguna, kami merencanakan rekrutmen **3 asisten laboratorium, 1 mahasiswa, dan 1 dosen**. Kelima penguji akan mencoba perintah yang sama agar hasil antar-pengguna dapat diamati. Rekrutmen dan pengujian tersebut merupakan rencana kegiatan yang akan dilakukan setelah prototipe siap diuji.

## Solusi yang Diusulkan

Voice Slide Control akan menerima audio dari mikrofon dan menampilkan hasil transkripsi selama pengguna berbicara. Ketika sistem memperoleh perintah final yang sesuai dengan aturan, aplikasi akan menjalankan navigasi slide. Ucapan biasa tetap dapat ditampilkan sebagai teks tanpa dimaksudkan sebagai perintah.

Sebagai contoh, seorang asisten laboratorium yang sedang memperagakan alat dapat mengatakan “Next slide” untuk melanjutkan materi. Ketika perlu mengulang penjelasan, pengguna dapat mengatakan “Previous slide”. Jika ingin menuju bagian tertentu, pengguna dapat mengatakan “Go to slide seven”. Antarmuka akan menyediakan tombol mulai dan berhenti mendengarkan, tampilan transkripsi, posisi slide, serta riwayat aksi untuk membantu pengguna memeriksa hasilnya.

## Dataset

### Sumber Dataset

Kami merencanakan penggunaan **LibriSpeech ASR Corpus**, khususnya subset **test-clean**, sebagai dataset evaluasi transkripsi. Dataset ini menyediakan rekaman pembacaan bahasa Inggris beserta transkrip referensinya dan tersedia melalui OpenSLR dengan lisensi CC BY 4.0. Untuk menjaga eksperimen tetap sederhana, kami akan memilih **100 klip dari sedikitnya lima pembicara**. Daftar klip ditetapkan sebelum evaluasi dan tidak digunakan untuk menyetel konfigurasi sistem.

Dataset ini dipilih karena memiliki ucapan berbentuk kalimat, transkrip referensi untuk menghitung kesalahan kata, dan identitas pembicara untuk membantu pencatatan hasil. LibriSpeech digunakan untuk mengevaluasi model pretrained, bukan untuk melatih ulang model. Karena rekamannya berupa pembacaan audiobook, hasil pada dataset ini akan dilaporkan terpisah dari pengujian aplikasi saat presentasi.

[Sumber dataset LibriSpeech](https://www.openslr.org/12)

### Data Pengujian Pengguna

Selain dataset publik, kami akan mengumpulkan rekaman dari lima penguji untuk menilai fungsi navigasi slide. Setiap penguji akan membaca satu paragraf penjelasan berbahasa Inggris, lima belas perintah yang terdiri atas lima percobaan untuk setiap jenis aksi, serta beberapa kalimat yang bukan perintah. Salah satu contoh kalimat bukan perintah adalah “The next slide contains our results”. Kalimat tersebut digunakan untuk memeriksa apakah sistem memindahkan slide ketika pengguna hanya menjelaskan materi.

Skrip dibaca pada kecepatan normal dan lebih cepat. Rekaman disimpan dengan persetujuan penguji, sedangkan identitasnya disamarkan sebagai U1 sampai U5. Transkrip referensi akan mengikuti ucapan yang benar-benar dihasilkan, termasuk apabila terdapat kata yang berubah, terlewat, atau diulang saat membaca.

## Metodologi

### Pengumpulan dan Pemeriksaan Audio

Pada tahap awal, kami akan menyiapkan klip LibriSpeech, skrip pengujian, dan rekaman pengguna. Pemeriksaan dilakukan terhadap durasi, transkrip, serta format audio agar setiap data dapat diproses secara konsisten. Dalam penggunaan langsung, aplikasi menangkap audio mikrofon secara berkelanjutan dan memasukkannya ke dalam antrean pemrosesan.

### Preprocessing Audio

Tahap preprocessing dilakukan untuk menyiapkan audio sesuai dengan masukan recognizer. Audio mikrofon digunakan dalam format mono dengan sampling rate 16 kHz. Antrean audio diatur agar pemrosesan dapat berjalan selama pengguna berbicara. Pemilihan mikrofon dan kualitas input juga diperiksa karena audio yang terlalu kecil, terpotong, atau tidak jelas dapat memengaruhi hasil pengenalan.

### Model Pengenalan Suara

Kami menggunakan pendekatan pretrained dengan model **Vosk English vosk-model-small-en-us-0.15** yang berukuran sekitar 40 MB dan dapat dijalankan secara lokal. Model dimuat ke dalam aplikasi untuk melakukan inferensi, yaitu mengubah audio baru menjadi teks menggunakan bobot yang sudah dilatih oleh pembuat model. Pelatihan model baru belum dimasukkan dalam ruang lingkup proposal dasar.

Satu model tersebut digunakan dengan dua konfigurasi decoder. Decoder umum digunakan untuk menampilkan transkripsi ucapan, sedangkan decoder dengan kosakata terbatas digunakan untuk menghasilkan kandidat perintah. Hasil sementara dapat ditampilkan selama pengguna berbicara, tetapi hanya hasil final yang dapat diproses menjadi aksi. Kedua decoder ini menggunakan model pretrained yang sama dan tidak menunjukkan adanya dua model baru yang dilatih.

[Sumber model Vosk](https://alphacephei.com/vosk/models)

### Ekstraksi Fitur MFCC Manual

Kami juga menerapkan ekstraksi fitur Mel Frequency Cepstral Coefficients atau MFCC secara manual untuk melihat karakteristik audio. Proses dimulai dengan membagi audio menjadi frame, menerapkan Hamming window, menghitung FFT, membentuk Mel filter bank, menghitung log energi, dan menerapkan DCT. Hasil fitur ditampilkan melalui heatmap dan nilai numerik agar proses ekstraksi dapat diamati.

Dalam rancangan saat ini, MFCC manual merupakan cabang analisis terpisah dan belum menjadi masukan Vosk. Model pretrained tersebut menjalankan pemrosesan fitur internalnya sendiri. Oleh karena itu, kesesuaian penggunaan MFCC sebagai analisis terpisah dengan arahan dosen masih perlu dipastikan. Apabila MFCC manual diwajibkan menjadi masukan model pengenal, diperlukan penambahan model berbasis fitur tersebut beserta proses pelatihan dan pengujiannya.

### Pemeriksaan Perintah dan Navigasi Slide

Teks final yang dihasilkan recognizer akan diperiksa berdasarkan pola perintah, skor pengenalan, serta ketersediaan nomor slide. Perintah yang digunakan adalah sebagai berikut:

- **Next slide** atau **Next slides** digunakan untuk berpindah satu slide ke depan.
- **Previous slide** atau **Previous slides** digunakan untuk berpindah satu slide ke belakang.
- **Go to slide number** atau **Go to slides number** digunakan untuk menuju nomor slide yang disebutkan. Kata number diganti dengan one sampai ten atau angka 1 sampai 10, misalnya “Go to slide seven”.

Pengguna perlu mengucapkan satu perintah lengkap, kemudian memberi jeda agar recognizer dapat menyelesaikan ujaran. Kalimat penjelasan yang hanya memuat kata perintah tidak diterima sebagai pola perintah lengkap. Sistem juga memeriksa identitas kejadian agar hasil yang sama tidak diproses berulang. Setelah navigasi dilakukan, aplikasi membaca kembali posisi slide dari PowerPoint dan menampilkan riwayat aksi. Pemeriksaan ini mengurangi peluang kesalahan, tetapi hasil pengenalan yang keliru tetap dapat menimbulkan salah pemicu dan perlu diuji.

### Alur Sistem

Alur utama dimulai dari mikrofon, dilanjutkan dengan pemeriksaan format audio, pengenalan suara lokal, pemeriksaan perintah final, dan navigasi slide. Transkripsi ditampilkan pada antarmuka agar pengguna dapat memeriksa hasil pengenalan. Audio yang sama juga diproses melalui ekstraksi MFCC manual untuk menampilkan fitur, tanpa digunakan sebagai pemicu navigasi pada implementasi saat ini.

### Rencana Eksperimen

Kami akan melakukan pengujian baseline, E2 atau pembicara berbeda, dan E3 atau kecepatan bicara berbeda. Penamaan kondisi mengikuti bagian Experimental Evaluation pada brief proyek.

- **Baseline:** salah satu penguji membaca skrip pada kecepatan normal di ruang relatif tenang dengan mikrofon tetap. Hasilnya digunakan sebagai acuan awal.
- **E2 Pembicara berbeda:** kelima penguji membaca skrip yang sama pada kecepatan normal untuk melihat variasi pengenalan antar-pembicara.
- **E3 Kecepatan bicara berbeda:** kelima penguji mengulangi skrip dengan kecepatan lebih cepat. Hasil normal dan lebih cepat dibandingkan pada penguji yang sama.

Mikrofon, jarak, lingkungan, skrip, dan konfigurasi model dijaga sama sejauh memungkinkan. Kecepatan diubah melalui pembacaan langsung, bukan dengan mempercepat berkas audio, dan durasi bacaan dicatat untuk memeriksa perbedaan kondisi. Setiap sesi dimulai dari slide satu dengan urutan perintah yang tujuan akhirnya telah ditetapkan. Hasil LibriSpeech dilaporkan terpisah dan tidak digunakan untuk menyimpulkan pengaruh pembicara melalui perbandingan langsung dengan rekaman pengguna.

Dalam pengujian aplikasi, kami akan mencatat perintah yang perlu diulang, kegagalan pengenalan, serta perpindahan slide yang salah. Setelah mencoba aplikasi, setiap penguji akan memberikan penilaian skala 1 sampai 5 dan komentar mengenai kemudahan penggunaan, kejelasan keluaran, responsivitas, serta kepuasan. Komentar tersebut akan dibahas bersama hasil teknis agar penyebab masalah dapat ditelusuri.

## Metrik Evaluasi

Kami akan menggunakan metrik berikut untuk mengevaluasi pengenalan suara dan fungsi aplikasi:

1. **Word Error Rate atau WER:** menghitung substitusi, penghapusan, dan penambahan kata dibandingkan dengan transkrip referensi. Rumusnya adalah WER = (S + D + I) / N × 100%, dengan N sebagai jumlah kata referensi. WER transkripsi umum dan kandidat perintah dilaporkan secara terpisah.
2. **Keberhasilan aksi:** persentase perintah yang menghasilkan jenis aksi dan nomor slide akhir sesuai tujuan.
3. **False reject rate:** persentase perintah valid yang tidak menghasilkan aksi.
4. **Aksi tidak diinginkan:** jumlah perpindahan slide ketika pengguna tidak memberikan perintah, disertai durasi pengamatan.
5. **Real Time Factor atau RTF:** perbandingan waktu pemrosesan dengan durasi audio. Hasil pemrosesan berkas ini tidak langsung dianggap sebagai ukuran responsivitas antarmuka.
6. **Penilaian pengguna:** skor dan komentar mengenai pengalaman menggunakan aplikasi.

Normalisasi huruf, tanda baca, dan angka ditetapkan sebelum penilaian serta diterapkan sama pada referensi dan keluaran. Contoh kesalahan akan dianalisis untuk melihat kata atau perintah yang sering tertukar. Rencana pengujian ini belum dinyatakan sebagai hasil eksperimen akhir.

## Risiko dan Mitigasi

Berdasarkan eksplorasi prototipe, salah satu kendala yang ditemukan adalah ucapan yang berubah menjadi kata lain atau tidak dikenali dengan baik. Kondisi ini dapat menyebabkan pengguna mengulang perintah. Untuk menguranginya, kami akan memeriksa mikrofon dan kualitas rekaman, menggunakan decoder perintah terfokus, serta menganalisis pola kesalahan pengucapan antar-pengguna.

Risiko lain adalah kalimat penjelasan dianggap sebagai perintah sehingga slide berpindah tanpa diminta. Sistem akan memeriksa pola perintah lengkap, skor pengenalan, dan hasil final serta menyediakan tombol Stop untuk menghentikan penerimaan aksi. Kalimat bukan perintah juga dimasukkan dalam pengujian untuk mengamati risiko tersebut.

Kesalahan arah, nomor slide, aksi ganda, dan hasil yang muncul setelah sesi dihentikan merupakan kasus yang perlu dicegah dan diuji. Mitigasinya dilakukan melalui validasi tujuan, pembacaan kembali posisi slide, pemeriksaan identitas kejadian, pembatasan antrean, serta penolakan aksi dari sesi yang sudah berhenti. Kasus-kasus ini belum semuanya dinyatakan sebagai kejadian yang telah dialami pengguna.

## Sumber Acuan

- FINAL_PROJECT_Speech_Recognition_CASE, terutama ketentuan pengenalan lokal dan model pretrained, lima penguji, eksperimen, metrik, serta analisis kesalahan.
- [LibriSpeech ASR Corpus pada OpenSLR](https://www.openslr.org/12)
- [Daftar model Vosk](https://alphacephei.com/vosk/models)

## Catatan Alur untuk Presentasi

### Alur Penggunaan Prototipe

1. Buka aplikasi dan pilih Demo slides untuk demonstrasi awal. Untuk penggunaan PowerPoint, buka presentasi lalu hubungkan target melalui aplikasi.
2. Klik Mulai mendengarkan dan ucapkan satu perintah, misalnya “Next slide”, kemudian beri jeda.
3. Mikrofon menangkap audio dan mengirimkannya secara bertahap ke Vosk. Panel pretrained menampilkan transkripsi dan kandidat perintah.
4. Aplikasi memeriksa hasil final, pola perintah, skor, dan nomor tujuan. Perintah yang diterima dijalankan, lalu posisi slide dan riwayat aksi diperbarui.
5. Audio yang sama dihitung menjadi MFCC manual dan ditampilkan sebagai heatmap serta angka fitur. Cabang ini belum menghasilkan teks atau aksi.
6. Klik Stop setelah demo. Pilihan mikrofon dan diagnostik tersedia melalui Pengaturan.

### Hubungan Dataset Model dan MFCC

Model pretrained sudah memiliki bobot hasil pelatihan dari pembuatnya. Prototipe memuat bobot tersebut untuk inferensi lokal. Mengulang ucapan saat demo tidak otomatis melatih ulang model. LibriSpeech dan rekaman pengguna dalam proposal ini digunakan untuk evaluasi, sedangkan kode proyek menangani mikrofon, integrasi recognizer, pemeriksaan perintah, navigasi, antarmuka, pencatatan, serta MFCC manual.

Dua panel pada prototipe menunjukkan keluaran ASR pretrained dan analisis fitur MFCC. Saat ini belum ada classifier yang memetakan MFCC manual menjadi kata. Dengan demikian, kedua panel belum menunjukkan dua model pengenal yang dapat dibandingkan akurasinya. Jika dosen mewajibkan MFCC manual sebagai input model, jalur pengembangan yang perlu ditambahkan adalah MFCC, model pengenal perintah, lalu label perintah, disertai data berlabel, pelatihan, dan evaluasi tersendiri.

### Contoh Penjelasan saat Demo

“Prototipe kami menangkap suara mikrofon dan memprosesnya secara lokal menggunakan Vosk pretrained. Hasil pengenalan ditampilkan sebagai teks, kemudian perintah final yang valid digunakan untuk menggerakkan slide. Audio yang sama juga kami proses menjadi MFCC secara manual dan tampilkan pada panel terpisah. Untuk saat ini, MFCC digunakan sebagai analisis fitur. Kami ingin memastikan apakah fitur tersebut wajib menjadi masukan model pengenal sesuai arahan proyek.”

### Pertanyaan untuk Dosen

Apakah hasil MFCC manual wajib menjadi input model pengenal, atau implementasi dan analisis MFCC terpisah dapat memenuhi ketentuan ekstraksi fitur? Jawaban ini akan menentukan apakah tahap berikutnya berfokus pada evaluasi sistem pretrained atau penambahan model pengenal berbasis MFCC.
