# SecureMessenger

Aplikasi chat desktop terenkripsi untuk Tugas Akhir Kriptografi. Client PySide6 (Windows) terhubung ke server TCP mandiri (Ubuntu). Enkripsi terjadi di client; server hanya meneruskan ciphertext.

## Fitur

- Flashdisk sebagai dongle (kunci fisik)
- Login password (Scrypt + salt)
- Login wajah menggunakan kamera (LBPH)
- Aplikasi terkunci otomatis jika dongle dicabut
- Pesan teks: Vigenère + AES-256-GCM (`SM2:`)
- File: ChaCha20-Poly1305 (`SF1:`)
- Steganografi PNG: LSB + AES-GCM + Scrypt (`STG1:`)
- Chat grup dengan enkripsi per anggota
- Hash chain SHA-256 lokal (SQLite) untuk integritas pesan

## Persyaratan

- Windows 10/11 (client) dan Ubuntu Server di VirtualBox (server)
- Python 3.11 (jangan 3.13+)
- Webcam + flashdisk untuk demo tanpa `dev_mode`
- Dependensi: lihat `requirements.txt`

## Instalasi

```powershell
py -3.11 -m venv env
.\env\Scripts\Activate.ps1
pip install -r requirements.txt
```

Cek OpenCV:

```powershell
python -c "import cv2; print(hasattr(cv2, 'face'))"
```

Output harus `True`.

## Struktur Folder (ringkas)

```text
ProyekKripto/
├── main.py                  # jalankan client di Windows
├── requirements.txt
├── server/server.py         # jalankan server di Ubuntu
├── config/                  # device_config.json, server_config.json, identity_keys/
├── src/                     # database, network, security, ui
├── scripts/                 # setup_dongle.py, train_wajah.py
├── models/                  # face_model.yml, face_labels.json
├── dataset/user1/           # foto wajah (5-10 foto)
├── data/                    # secure_messenger.db
├── tests/                   # test_*.py
├── docs/                    # penjelasan_proyek.md, PROTOCOL.md
└── _archive/                # file legacy, tidak dipakai main.py
```

Detail lengkap ada di `docs/penjelasan_proyek.md` bagian 7.

## Menjalankan Server (Ubuntu)

Salin folder proyek (atau minimal `server/` dan `config/server_config.json`) ke Ubuntu. Jalankan:

```bash
python server/server.py
```

Server listen di port 5000. Pastikan IP di `config/server_config.json` sesuai IP Ubuntu (Bridged Adapter).

## Menjalankan Client (Windows)

1. Siapkan 5-10 foto wajah di `dataset/user1/`.
2. Latih model wajah (sekali saja):
   ```powershell
   python scripts/train_wajah.py
   ```
   Hasil: `models/face_model.yml` + `models/face_labels.json`.
3. Colok flashdisk, daftarkan dongle (sekali saja):
   ```powershell
   python scripts/setup_dongle.py
   ```
4. Jalankan aplikasi:
   ```powershell
   python main.py
   ```

Login: username/password → cek dongle → verifikasi wajah (tekan SPACE) → chat.

## Uji Coba

1. Dongle dicek ✅
2. Kamera terbuka. Wajah terdaftar ditandai kotak hijau + nama.
3. Wajah orang lain ditandai kotak merah + "Tidak dikenal".
4. Tekan `SPACE` untuk verifikasi, lalu masuk ke aplikasi.
5. Cabut flashdisk saat aplikasi berjalan → aplikasi terkunci otomatis.
6. Kirim pesan ke kontak lain → ciphertext `SM2:` tampil di bubble dan di kolom `ciphertext` tabel `messages`.
7. Kirim file → ciphertext `SF1:` → penerima download & buka.
8. Buka menu steganografi → buat stego PNG → kirim sebagai file → penerima ekstrak.
9. Buka panel blockchain → `verify_chain()` harus valid; ubah satu baris di SQLite → verifikasi gagal.

## Chat Grup

1. Pastikan calon anggota online.
2. Klik **+ Group** di sidebar, isi nama grup, centang anggota, lalu **Buat Grup**.
3. Grup muncul di daftar chat semua anggota. Pilih grup untuk kirim pesan/file.

Enkripsi grup: satu salinan ciphertext per anggota memakai shared key pairwise X25519 + HKDF. Server hanya menyimpan daftar anggota (`groups.json`) dan meneruskan ciphertext.

Batasan: anggota harus online saat grup dibuat; anggota offline saat pesan dikirim tidak menerima pesan itu. Steganografi masih ke kontak pribadi saja.

## Drag and Drop File

Seret satu atau beberapa file dari Explorer ke jendela chat. Folder diabaikan. Batas ukuran file 700 KB.

## Catatan Penting

- `dev_mode`: untuk pengembangan tanpa dongle/kamera, tambahkan `"dev_mode": true` ke `config/device_config.json`. **Harus `false` saat demo.**
- Jangan commit `config/identity_keys/`, `data/*.db`, `models/*.yml`, `dataset/`, `dongle.key`, atau `keys.enc`.
- Protokol lama di `docs/PROTOCOL.md` belum sinkron dengan implementasi sekarang (masih menyebut WebSocket/Fernet). Rujukan implementasi adalah `docs/penjelasan_proyek.md` dan kode di `src/`.
- File legacy tidak dihapus permanen, tetapi dipindahkan ke `_archive/`. Panduan AI (`AGENTS.md`, `CLAUDE.md`) sudah dihapus dari repo sesuai permintaan.
