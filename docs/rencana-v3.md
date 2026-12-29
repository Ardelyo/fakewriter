# FakeWriter v3: rencana, riset, dan arsitektur

Disusun 29 Desember 2026. Status: tahap 1 dan 2 sudah ditulis, kecuali uji tonton dan uji di IDE JetBrains. Tahap 3 sampai 5 belum.

## Ringkasan

**Arah:** FakeWriter menjadi alat untuk *menampilkan* teks atau kode yang sudah disiapkan, seolah diketik langsung. Pengguna utamanya pembuat tutorial dan pembicara, lalu guru dan pembuat film.

**Yang dibangun, berurutan:**

1. **Ritme yang benar.** Beberapa angka di mesin sekarang tidak cocok dengan data penelitian.
2. **Mode kode.** Tempel kode, lalu diketik baris demi baris dengan kebiasaan programmer.
3. **Kendali panggung.** Titik berhenti, lanjut setelah gangguan, dan tombol darurat.
4. **Gaya programmer penuh.** Kerangka dulu, kembali ke atas menambah import, dan mengubah kode lama. Ini perlu ekstensi VS Code.

**Mode kode lolos uji awal.** Kode diketik ke VS Code asli, lengkap dengan typo dan koreksinya, dan hasilnya persis sama. Syaratnya, bantuan otomatis editor dimatikan. Editor lain belum diuji.

**Risiko terbesar adalah peminat, bukan teknis.** Ghost Coder, pesaing terdekat di Windows, punya mode kode dasar tetapi baru 0 bintang dan 1 unduhan pemasang di GitHub. Karena itu ada uji ke orang sungguhan sebelum membangun ekosistem.

> **Titik berhenti (cue):** tempat FakeWriter menunggu sampai kamu menekan Lanjut.

---

## 1. Apa yang sudah diuji

Kode diketik otomatis ke VS Code 1.151, lalu file tersimpan dibandingkan dengan aslinya. File contoh pendek, kecuali disebut lain.

| Cara | Python | JS | TS | HTML | CSS | Go | JSX |
|---|---|---|---|---|---|---|---|
| Tombol polos, setelan bawaan (cara FakeWriter sekarang) | rusak | rusak | – | – | – | – | – |
| Tombol + trik hapus indentasi | persis | persis | persis | persis | persis | **rusak** | **rusak** |
| **Tombol polos + setelan demo** | persis | persis | – | persis | – | persis | persis |
| **Sama, dengan typo dan koreksi** | persis | – | – | persis | – | persis | persis |
| **Ekstensi percobaan** | persis | persis | – | persis | – | persis | persis |

– berarti belum diuji.

- **File panjang:** 223 baris Python dengan 482 Backspace persis sama pada 12 milidetik per tombol. Pada 4 milidetik, VS Code tidak sanggup mengikuti dan file tidak tersimpan. Jadi perlu batas kecepatan.
- **Penyebab rusak:** VS Code menambah indentasi, kurung tutup, dan awalan komentar sendiri, lalu FakeWriter mengetiknya sekali lagi.
- **Batas uji ini:** memakai pengirim tombol dan pembuat typo milik FakeWriter dengan jeda tetap, belum lewat aplikasi lengkap. Vim, editor lain, dan Backspace dari pengguna belum diuji.

---

## 2. Supaya lebih manusiawi

### 2.1 Yang harus dibetulkan

| Bagian | Sekarang | Menurut data | Perbaikan |
|---|---|---|---|
| Porsi Backspace, gaya "Natural" | sekitar 3,8% | rata-rata 6,3% dari tombol [1] | Naikkan ke 5 sampai 7% |
| Hubungan cepat dan salah | dua slider terpisah | pengetik cepat 3,4%, lambat 9% [1] | Persona yang mengikat keduanya, dengan variasi lebar |
| Jenis typo | huruf tertukar 16% | tertukar hanya 3 sampai 11% [2]. Sisanya, untuk salah, terlewat, dan kelebihan huruf: pengetik lambat 64/22/14, cepat 46/27/27 [1] | Bobot berbeda per persona |
| Tombol salah yang dipilih | acak dari semua tetangga | 43% di baris yang sama, 15% kolom yang sama, 10% cermin tangan lain [2] | Beri bobot |
| Huruf tertukar | di mana saja | sekitar 80% antar dua tangan pada pengetik mahir [2] | Batasi |
| Jeda sebelum Backspace pertama | sekitar 0,27 detik | 2,7 sampai 2,9 kali jeda normal [3] | Perpanjang |
| Jeda setelah titik | jatuh **sebelum spasi** | spasi secepat huruf, jeda jatuh sebelum huruf berikutnya [4] | Pindahkan |
| Kecepatan | disamakan tiap 200 huruf | berubah sesuai isi | Hitung sekali per persona |

Yang sudah cocok dan dipertahankan: jarak antara salah dan sadar (46% langsung, 28% setelah satu huruf [3]), serta pola acak jedanya.

Belum ada penelitian tentang detail mana yang disadari penonton. Dugaan saya, letak jeda dan koreksi yang terlihat lebih terasa daripada selisih kecil antar jari. Uji tonton di tahap 1 akan menjawabnya.

### 2.2 Persona dan suasana

- **Persona = siapa yang mengetik.** Dua jari (25 kata per menit), Sehari-hari (50), Cepat (90).
- **Suasana = sedang apa.** *Menyalin* mengalir terus. *Mengarang* kadang berhenti sebelum kata mana pun, lebih lama di awal kalimat, dan kadang menghapus beberapa kata lalu menulis ulang.

Pada siswa kelas 8, Backspace sekitar 9% saat menyalin dan 18% saat mengarang [4].

### 2.3 Akal sehat tentang keyboard

- **Cara menghapus:** ketuk untuk beberapa huruf, tahan untuk yang lebih panjang. Ctrl+Backspace hanya di aplikasi yang sudah diuji, karena jumlah huruf yang terhapus harus pasti.
- **Tangan berpindah:** tombol pertama setelah Backspace lebih lambat bila memakai tangan kanan.
- **Pasangan huruf yang sering muncul lebih cepat**, deretan acak seperti kata sandi jauh lebih lambat.
- **Tata letak:** tetangga tombol mengikuti QWERTY, AZERTY, dan lainnya.

Tidak dibuat: simulasi lelah. Efeknya terlalu kecil untuk sesi pendek.

---

## 3. Mode kode

### 3.1 Bagaimana programmer mengetik

| Perilaku | Bukti | Yang dibuat |
|---|---|---|
| Huruf cepat, ganti jenis karakter lambat | huruf 174 ms, simbol ke simbol 196 ms, ganti jenis 474 ms, ke tombol panah 662 ms; sudah termasuk waktu berpikir [5] | Irama per jenis karakter, dihitung bersama jeda supaya tidak dobel |
| Banyak menghapus | 12,4% tombol adalah Backspace [6] | Sedikit untuk demo rapi, sekitar 8 sampai 12% untuk natural |
| Tidak selalu dari atas ke bawah | terlihat pada 42 mahasiswa, lajunya tidak diketahui [7] | Kerangka dulu, dan sesekali kembali ke atas |
| Memakai pelengkap otomatis | 17% karakter Python, 33% Java [8] | Ketik awal kata, sisanya muncul sekaligus |
| Kurung dan kutip tidak berpasangan | terbanyak dari 18 kesalahan pemula Java yang dihitung [9] | Sesekali kurung lupa, dibetulkan setelah baris selesai |
| Sering dijalankan | sekitar tiap 3 menit [10] | Titik "jalankan" yang ditandai pengguna |

"Kerangka dulu" dan seberapa sering kembali ke atas adalah pilihan desain. Tidak ada data yang mengukurnya.

Programmer sungguhan menghabiskan sebagian besar waktu untuk membaca dan berpikir. Meniru waktu aslinya akan membosankan, jadi yang ditiru **polanya**, dengan jeda yang dipadatkan.

### 3.2 Tiga gaya

1. **Lurus.** Baris demi baris, dengan irama kode, typo di nama, dan jeda di awal blok. Bisa lewat tombol biasa.
2. **Kerangka dulu.** Tulis bentuknya, isi, lalu kembali menambah yang kurang. Perlu posisi kursor yang pasti, jadi lewat ekstensi.
3. **Mengubah kode lama.** Beri versi A dan B, lalu FakeWriter mengetik perubahannya. Juga lewat ekstensi.

Contoh gaya 2:

```
import json                  <- langkah 4: kembali ke atas, baru sadar perlu ini

def load(path):              <- langkah 1
    with open(path) as f:    <- langkah 2
        return json.load(f)  <- langkah 3: ketik "jsno", hapus, "json"
```

### 3.3 Aturan yang tidak boleh dilanggar

- **Hasil akhir sama dengan kode yang ditempel**, setelah tanda titik berhenti dibuang. Jenis akhir baris mengikuti editor. Ini hanya dijanjikan di editor yang sudah diuji dengan setelan demo.
- **Jujur soal kepastian.** Tombol biasa tidak bisa membaca hasilnya, jadi statusnya "terkirim". Hanya ekstensi yang bisa bilang "cocok".
- **Tidak pernah menyimpan, menjalankan, atau menerima saran AI** tanpa diminta.
- **Kalau kursor mungkin berpindah, berhenti.** Jangan menebak.

---

## 4. Arsitektur

```mermaid
flowchart LR
  A[Naskah<br/>teks atau kode<br/>+ titik berhenti] --> B[Pembaca<br/>pecah jadi kata,<br/>simbol, blok]
  B --> C[Sutradara<br/>urutan langkah]
  C --> E[Sesi<br/>langkah sekarang,<br/>jeda, lanjut]
  E --> D[Pemeran<br/>irama dan typo]
  D --> F{Penghubung}
  F --> G[Tombol Windows]
  F --> H[Ekstensi VS Code]
  F --> I[Pratinjau]
  H -. isi dokumen .-> E
  J[Penjaga kursor] --> E
```

| Bagian | Tugas | Asal |
|---|---|---|
| **Pembaca** | Mengenali kata, nama, simbol, blok, titik berhenti | Baru |
| **Sutradara** | *Apa* yang ditulis lebih dulu | Baru |
| **Sesi** | Langkah sekarang, jeda, lanjut, kunci jendela | `core/engine.py`, **dirombak** |
| **Pemeran** | *Bagaimana* jari mengetiknya | `core/humanizer.py`, dikembangkan |
| **Penghubung** | Mengirim ke tujuan | `core/win32.py`, dikembangkan |
| **Penjaga kursor** | Menjeda bila ada klik, panah, atau pintasan | Baru |

**Perubahan inti ada di Sesi.** Sekarang rencana dihitung ulang dari teks tiap sekitar 200 huruf dan tiap kali pengguna menekan Backspace, jadi titik berhenti akan hilang. Di v3:

- Sutradara membuat daftar langkah tetap: tulis, hapus, pindah kursor, jeda, berhenti, lengkapi.
- Pemeran hanya menghitung ulang ketikan di dalam langkah yang sedang berjalan.
- Backspace pengguna boleh mundur melewati batas langkah. Titik berhenti yang sudah lewat tidak dipicu lagi.

**Setiap penghubung menyebutkan kemampuannya.** Tombol Windows tidak bisa memastikan posisi kursor, jadi Sutradara otomatis memakai gaya Lurus di sana.

**Uji utamanya tetap satu:** memutar ulang semua langkah harus menghasilkan naskah asli.

### Setelan demo untuk VS Code

Tombol **"Siapkan VS Code"** membuka VS Code dengan folder data terpisah, seperti yang diuji. Setelan pribadimu tidak berubah.

- **Dimatikan:** indentasi otomatis, kurung dan kutip otomatis, penutup tag, saran, saran AI sebaris, deteksi indentasi, dan penghapusan 4 spasi sekaligus (`useTabStops`). Tanpa yang terakhir, satu Backspace di indentasi bisa menghapus 4 spasi padahal FakeWriter mencatat satu.
- **Disalin:** tema dan ukuran huruf, supaya tidak terlihat seperti editor orang lain.
- **Belum terjawab:** ekstensi pribadi tidak ikut. Perlu diuji mana yang aman dibawa.
- **Penanda** di judul jendela, supaya cek kesiapan tahu setelan ini sedang dipakai.

### Keputusan teknis

| Keputusan | Alasan | Yang ditolak |
|---|---|---|
| Tetap Python | Inti logikanya kecil dan teruji | Tulis ulang: mahal, tidak menambah kemanusiaan |
| Setelan demo dulu, ekstensi belakangan | Terbukti persis dan lebih murah | Ekstensi dulu: sudah ada lebih dari 20 yang serupa |
| Ekstensi hanya "tangan", otak di desktop | Satu mesin, satu perilaku | Dua mesin yang bisa berbeda |
| Ekstensi mengubah dokumen langsung (`TextEditor.edit`) | Tidak terpengaruh setelan editor | Perintah `type`, bentrok dengan ekstensi Vim |
| Ekstensi dan aplikasi tersambung lewat named pipe yang izinnya dibatasi ke sesi pengguna | Halaman web semestinya tidak bisa menyambung | WebSocket lokal: celah serupa pernah terjadi (CVE-2025-52882) |

---

## 5. Pengalaman pengguna

### 5.1 Alur utama

```
1. Tempel       ->  2. Pilih adegan     ->  3. Tampil
   "Python, 42      Bicara | Tutorial       klik jendela tujuan,
    baris"          Kelas  | Film           tekan tombol utama
                    perkiraan: 3 mnt 20 dtk
```

Pengguna memilih **adegan**, bukan belasan setelan. Slider pindah ke "Atur sendiri".

| Adegan | Digerakkan oleh | Sifat |
|---|---|---|
| **Bicara** | tombol apa pun | Typo sedikit, menunggu di titik berhenti |
| **Tutorial** | otomatis | Jeda setelah tiap pernyataan, durasi bisa ditargetkan |
| **Kelas** | tombol apa pun | Pelan, menunggu di akhir baris, kesalahan sengaja di tempat yang ditandai |
| **Film** | tombol apa pun | Ketikan tiap pengambilan gambar sama, ulang seketika |

**Widget** di semua adegan ini hanya berupa titik kecil dan tidak ikut terekam. Sekarang bawaannya menampilkan teks berikutnya dan ikut terekam, sehingga membocorkan isi demo.

### 5.2 Titik berhenti

**Cara utama:** klik nomor baris di FakeWriter. Untuk yang ingin menyimpannya di file, bisa ditulis sebagai komentar satu baris yang tidak ikut diketik:

```python
#~ berhenti buka file
with open(path) as f:
#~ salah: return jsn.load(f)
    return json.load(f)
#~ jalankan
```

- `berhenti` menunggu tombol Lanjut. Namanya muncul di jendela FakeWriter.
- `salah:` mengetik versi keliru dari baris berikutnya, menunggu, lalu membetulkannya. Cocok untuk mengajar.
- `jalankan` menunggu sampai kamu menyimpan dan menjalankan sendiri.
- Bahasa lain memakai komentarnya: `//~`, `/*~ */`, `<!--~ -->`, dan `{/*~ */}` di JSX. Teks biasa memakai `#~`. Tulis `#~~` bila ingin `#~` benar-benar diketik.

### 5.3 Kendali di panggung

| Aksi | Tombol | Tahap |
|---|---|---|
| Lanjut atau jeda | tombol utama | 2 |
| Selesaikan blok ini sekarang | Shift + tombol utama | 2 |
| Darurat: berhenti, keyboard kembali normal, tidak mengulang | Ctrl + tombol utama | 2 |
| Kembali ke titik berhenti sebelumnya | Ctrl+Shift + tombol utama | 5, perlu ekstensi |

- **Tombol utama perlu bawaan baru.** F12, Ctrl+F12, dan Shift+F12 semuanya sudah dipakai VS Code. Penggantinya dipilih di tahap 2 dan dicoba di minimal dua laptop.
- **Menunggu tidak sama dengan jeda.** Saat menunggu di titik berhenti, tombol huruf tetap ditahan supaya ketikan asal tidak masuk ke kode.
- **Darurat langsung berlaku**, tidak menunggu jendela aplikasi.
- **"Stop and rewind" dipisah** menjadi Berhenti dan Ulang dari awal.
- **Tampilkan atau sembunyikan jendela** pindah ke ikon di dekat jam.

### 5.4 Cek kesiapan dan pertama kali pakai

Sebelum mulai, satu baris status memeriksa: teks ada, jendela benar, setelan demo aktif, tujuan tidak berjalan sebagai Administrator, dan tombol tidak bentrok. Kalau ada masalah, tampilkan cara membetulkannya.

Kalau proyektor menyalin layar laptop, penonton tetap melihat widget. Ingatkan pengguna memakai mode Extend atau mematikan widget.

Saat pertama dibuka, langsung ada contoh teks dan kotak latihan. Tidak ada tur.

---

## 6. Apa saja yang bisa dibuat dengan FakeWriter

| Kegunaan | Kecocokan | Catatan |
|---|---|---|
| Video tutorial kode, reels, shorts | Sangat kuat | Tidak perlu mengulang rekaman karena salah ketik |
| Demo langsung di acara | Sangat kuat | Nilainya di rasa aman dan tempo |
| Mengajar pemrograman | Kuat | Guru menjelaskan tanpa memikirkan ketikan |
| Film dan konten akting | Kuat, pasar kecil | Teknik serupa dipakai di WarGames (1983) |
| Video produk dan iklan aplikasi | Sedang | Mengetik di kolom pencarian atau chat |
| Uji aplikasi | Lemah | Alat uji yang ada lebih baik |

**Di luar rencana:** mengakali pengawas ujian, anti-cheat, atau pendeteksi keaslian tulisan. Itu merugikan orang lain dan membuat aplikasi mudah dianggap berbahaya oleh antivirus dan toko aplikasi.

## 7. Pesaing dan celahnya

Dibaca dari dokumentasinya, bukan dicoba langsung.

| Alat | Kuat di | Tidak tercantum |
|---|---|---|
| Ghost Coder (Windows) | Kode di aplikasi apa pun, maju per baris | Typo, tombol apa pun |
| TypeGhost (VS Code) | Typo, tombol apa pun, tanda di komentar | Di luar VS Code; typo saat mode tombol |
| Demo Time (VS Code) | Presentasi lengkap, 31 ribu instalasi | Typo dan koreksi |
| TypeCue, Typestream (macOS) | Naskah bertahap di semua aplikasi | Windows |

**Celah FakeWriter:** Windows, banyak aplikasi, tombol apa pun, typo yang meyakinkan, dan irama kode dalam satu alat. Saya tidak menemukan yang menggabungkan semuanya, tetapi alat kecil bisa saja terlewat.

---

## 8. Ekosistem

```mermaid
flowchart TB
  N[File naskah .fakewriter<br/>teks + titik berhenti + adegan] --> D[Aplikasi desktop]
  D --> P[Setelan demo<br/>per editor]
  D --> C[Perintah terminal<br/>fakewriter play demo.py]
  D <--> X[Ekstensi VS Code]
  X -.-> F[Cursor, VSCodium]
  N -.-> G[Berbagi naskah]
```

Garis putus-putus hanya dibuat bila ada yang meminta.

**Hambatan membagikan aplikasinya:**

- Aplikasi Python yang memantau keyboard rawan ditandai antivirus. Perlu ditandatangani dan dipindai tiap rilis.
- Tanda tangan Azure (sekitar $10 per bulan) untuk perorangan hanya tersedia di AS dan Kanada. Pilihan lain: sertifikat open source Certum (EUR 49) atau Microsoft Store.
- winget bisa menolak alat yang mirip program berisiko, jadi jangan dijadikan jalur utama.

---

## 9. Tahapan

Ukuran: K = kecil, S = sedang, B = besar.

| Tahap | Isi | Ukuran | Selesai bila |
|---|---|---|---|
| **1. Ritme** | Perbaikan di 2.1, persona, dua suasana | S | Backspace 5 sampai 7%, jeda sebelum Backspace pertama 2,5 sampai 3 kali normal, dan versi baru dipilih 15 dari 20 kali dalam uji tonton (5 orang, 4 pasang rekaman) |
| **2. Mode kode** | Sesi baru, gaya Lurus, titik berhenti, "Siapkan VS Code", penjaga kursor, cek kesiapan, tombol baru, selesaikan blok, paket zip tanpa perlu Python | B | 20 file nyata dalam 7 bahasa persis sama lewat aplikasi lengkap, dengan typo dan Backspace acak; minimal 5 di atas 200 baris dan 3 memakai Tab. Dicoba juga di Notepad, satu editor di browser, dan satu IDE JetBrains, lalu hasilnya ditulis apa adanya |
| **Pintu keputusan** | Beri ke 5 pembuat konten atau pembicara, bantu memasang, dan perlihatkan contoh "Kerangka dulu" di satu file | K | Minimal 3 memakainya untuk karya sungguhan. Catat terpisah: gagal memasang, takut tampil, atau memang tidak butuh |
| **3. Panggung** | Empat adegan, target durasi, mode latihan, dua bahasa | S | Dalam demo 10 menit, 5 salah klik yang disengaja selalu menjeda sebelum ada huruf masuk ke tempat salah, dan bisa lanjut dalam 10 detik |
| **4. Rilis** | Pemasang, tanda tangan, halaman unduh | S | Terpasang di laptop bersih tanpa Python |
| **5. Ekstensi** | Kerangka dulu, mengubah kode lama, kembali ke titik berhenti | B | 20 file yang sama persis dengan urutan tidak lurus |

Kalau "Kerangka dulu" menang jelas di pintu keputusan, tahap 5 maju sebelum tahap 4.

### Risiko

| Risiko | Penanganan |
|---|---|
| Peminat sedikit | Pintu keputusan sebelum ekosistem |
| Salah klik ke terminal di dalam VS Code | Kunci jendela tidak bisa membedakannya. Penjaga kursor yang menutup celah ini |
| Editor berubah setelah pembaruan | Uji langsung ke VS Code tiap rilis |
| Data riset tidak mewakili pengguna | Umumnya bahasa Inggris dan pelajar. Tidak ada data bahasa Indonesia. Slider tetap tersedia |

---

## 10. Keputusan yang diperlukan

1. **Pengguna utama.** Saran: pembuat tutorial kode, karena paling dekat dengan keinginan awal dan mudah diuji.
2. **Mulai dari mana.** Saran: tahap 1 lalu tahap 2. Kalau mode kode lebih mendesak, tahap 2 bisa didahulukan.

---

## Sumber

Angka bernomor sudah diperiksa silang ke sumbernya. Banyak penelitian memakai sampel kecil atau pelajar, jadi anggap sebagai titik awal. Angka tanpa nomor adalah pilihan desain atau hasil uji sendiri.

1. Dhakal dkk. 2018, 136 juta ketikan, 168 ribu orang: [PDF](https://userinterfaces.aalto.fi/136Mkeystrokes/resources/chi-18-analysis.pdf)
2. Grudin 1983, pola kesalahan mengetik: [PDF](https://gwern.net/doc/design/typography/1983-grudin.pdf)
3. Crump dan Logan 2013, jeda dan koreksi setelah salah: [PDF](https://www.crumplab.com/publications/Crump/files/4683/Crump%20and%20Logan%20-%202013%20-%20Prevention%20and%20correction%20in%20post-error%20performanc.pdf)
4. ETS RM-18-06, 463 siswa menyalin dan mengarang: [PDF](https://ets.org/Media/Research/pdf/RM-18-06.pdf)
5. Thomas dkk. 2005, irama mengetik kode, 38 mahasiswa: [PDF](https://cms.simula.no/sites/default/files/publications/Thomas.2005.1.pdf)
6. Yoon dan Myers 2011, 12 mahasiswa mengubah program: [PDF](https://ecs.wgtn.ac.nz/foswiki/pub/Events/PLATEAU/Program/plateau2011-yoon.pdf)
7. Urutan penulisan kode mahasiswa, 2025: [arXiv](https://arxiv.org/html/2509.03668v1)
8. JetBrains, porsi pelengkap otomatis: [arXiv](https://arxiv.org/html/2405.08704v3)
9. Blackbox, 900 ribu pelajar Java: [Kent](https://kar.kent.ac.uk/id/document/51177)
10. Siklus ubah dan jalankan, 11 profesional: [arXiv](https://ar5iv.labs.arxiv.org/html/2109.02682)

Alat dan platform: [Ghost Coder](https://github.com/sethstenzel/ghost-coder) · [TypeGhost](https://marketplace.visualstudio.com/items?itemName=PapaSidyMactarTRAORE.typeghost) · [Demo Time](https://demotime.show/references/settings/) · [WarGames](https://unsung.aresluna.org/were-going-to-start-out-by-going-to-the-fakey-folder/) · [tanda tangan kode Microsoft](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) · [Certum](https://shop.certum.eu/open-source-code-signing-on-simplysign.html) · [CVE-2025-52882](https://github.com/anthropics/claude-code/security/advisories/GHSA-9f65-56v6-gxw7) · [aturan winget](https://learn.microsoft.com/en-us/windows/package-manager/package/repository) · [tombol VS Code](https://code.visualstudio.com/docs/editing/editingevolved)
