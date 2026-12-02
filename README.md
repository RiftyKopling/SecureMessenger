# SecureMessenger

Aplikasi pesan rahasia dengan autentikasi **dongle flashdisk** dan **login biometrik (wajah)**.

Proyek tugas mata kuliah Kriptografi, Semester 5.

---

## Fitur

- Flashdisk sebagai dongle (kunci fisik)
- Login wajah menggunakan kamera
- Aplikasi terkunci otomatis jika dongle dicabut

---

## Persyaratan

- Windows 10/11
- Python 3.11 (jangan 3.13+)
- Webcam
- Flashdisk

---

## Instalasi

Jalankan perintah berikut di PowerShell:

```powershell
py -3.11 -m venv env
.\env\Scripts\Activate.ps1
pip install numpy==1.26.4 --only-binary :all:
pip install opencv-contrib-python==4.9.0.80 --only-binary :all:
```

Cek instalasi:

```powershell
python -c "import cv2; print(hasattr(cv2, 'face'))"
```

Output harus `True`.

---

## Struktur Folder

```text
ProyekKripto/
├── dataset/user1/        # foto wajah kamu (5-10 foto)
├── setup_dongle.py       # daftarkan flashdisk (sekali saja)
├── train_wajah.py        # latih model wajah (sekali saja)
├── app.py                # aplikasi utama
├── config.json           # dibuat otomatis
└── trainer.yml           # dibuat otomatis
```

---

## Cara Penggunaan

1. Siapkan 5-10 foto wajah di folder `dataset/user1/`.
2. Latih model wajah (sekali saja), hasilnya `trainer.yml`:
   ```powershell
   python train_wajah.py
   ```
3. Colok flashdisk, lalu daftarkan sebagai dongle (sekali saja):
   ```powershell
   python setup_dongle.py
   ```
4. Jalankan aplikasi:
   ```powershell
   python app.py
   ```

---

## Cara Uji Coba

Setelah `python app.py` dijalankan:

1. Dongle dicek ✅
2. Kamera terbuka. Wajah terdaftar ditandai **kotak hijau + nama**.
3. Wajah orang lain ditandai **kotak merah + "Tidak dikenal"**.
4. Tekan `SPACE` untuk verifikasi, lalu masuk ke aplikasi.
5. Coba dengan wajah orang lain, login harus gagal ❌
6. Cabut flashdisk, aplikasi harus terkunci otomatis.

---

---

## Chat Grup

1. Pastikan semua calon anggota sudah login dan online.
2. Klik tombol **+ Group** di sidebar, isi nama grup, centang anggota, lalu **Buat Grup**.
3. Grup muncul di bagian atas daftar chat milik semua anggota. Pilih grup untuk mengirim pesan atau file.

Cara kerja enkripsi grup:

- Tiap pasangan pengguna sudah punya shared key (X25519 + HKDF).
- Pesan teks grup dienkripsi per anggota dengan super enkripsi (Vigenere + AES-GCM), file grup dengan ChaCha20-Poly1305. Kuncinya adalah shared key antara pengirim dan anggota tersebut.
- Server hanya menyimpan daftar anggota grup (`groups.json`, di folder server) dan meneruskan ciphertext. Server tidak pernah memegang kunci atau isi pesan.
- Riwayat grup disimpan di tabel `group_messages` dalam bentuk ciphertext.

Batasan:

- Anggota harus online saat grup dibuat.
- Anggota yang offline saat pesan dikirim tidak menerima pesan itu (server belum menyimpan pesan sementara). Status di bawah nama grup menampilkan siapa yang belum menerima.
- Pengiriman gambar steganografi masih ke kontak pribadi saja.

## Drag and Drop File

Pilih kontak atau grup, lalu seret satu atau beberapa file dari Explorer ke jendela chat dan lepaskan. File dikirim seperti lewat tombol **Attach** (batas ukuran file tetap 700 KB). Folder diabaikan.
