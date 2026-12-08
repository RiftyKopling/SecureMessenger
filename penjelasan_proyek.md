# Mini Secure Chat — Aplikasi Chat Terenkripsi Berbasis Kriptografi

## 1. Latar Belakang & Tujuan

Proyek ini dibuat untuk memenuhi **Tugas Akhir mata kuliah Kriptografi**. Tujuannya adalah membangun aplikasi chat desktop yang **benar-benar berjalan antar komputer** dalam jaringan lokal (LAN), mendemonstrasikan berbagai teknik kriptografi klasik dan modern dalam satu sistem terpadu.

Setiap komponen dirancang untuk menunjukkan **satu teknik kriptografi spesifik**: autentikasi dongle, biometrik wajah, hashing password, enkripsi pesan (klasik + modern), enkripsi file, steganografi gambar, dan pertukaran kunci X25519.

## 2. Persyaratan Tugas & Pemenuhannya

| Persyaratan Tugas | Implementasi pada Proyek |
| :--- | :--- |
| Login biometrik + hanya bisa dihidupkan dengan dongle | Verifikasi wajah LBPH (OpenCV) + validasi serial flashdisk & file `dongle.key` (SHA-256). Kunci sesi diturunkan dari X25519 key exchange. |
| Login aplikasi menggunakan algoritma kriptografi | Password di-hash dengan **Scrypt (N=2¹⁴, r=8, p=1)** + salt acak 16 byte. Verifikasi `hmac.compare_digest`. |
| Pesan teks dienkripsi (algoritma modern & klasik) | **Super enkripsi**: Vigenère (klasik, kunci `KRIPTOGRAFI`) lalu AES-256-GCM (modern). Kunci AES dari shared secret X25519 + HKDF. Ciphertext ditampilkan di UI (prefix `SM2:`). |
| Pesan file dienkripsi berbeda dari teks | File dienkripsi dengan **ChaCha20-Poly1305**, kunci per-file dari HKDF (salt acak 16 byte). Prefix `SF1:`. |
| Pesan penting dienkripsi di database | Kolom `ciphertext` di SQLite selalu berisi ciphertext. Database lokal di client (`data/secure_messenger.db`). |
| Pesan gambar diamankan dengan steganografi | Teks dienkripsi AES-256-GCM (kunci dari Scrypt password), lalu disisipkan ke piksel PNG (LSB, header 32-bit). Prefix `STG1:`. |
| Aset penting diamankan dengan blockchain sederhana | Menggunakan SHA-256 hash chain lokal di SQLite klien (tidak terdistribusi). Melacak integritas pesan terenkripsi tanpa menyimpan plaintext. |

## 3. Arsitektur Sistem

Arsitektur **client–server terpusat** pada **jaringan lokal (LAN)**.

```
+----------------+        TCP (JSON line, port 5000)        +----------------------+
|  Client A      | <--------------------------------------> |  Server (Ubuntu VM)  |
|  (PySide6)     |                                          |  - TCP server        |
+----------------+                                          |  - Broadcast msg     |
                                                            |  - Public key relay  |
+----------------+        TCP (JSON line, port 5000)        |  - User registry     |
|  Client B      | <--------------------------------------> |                      |
|  (PySide6)     |                                          +----------------------+
+----------------+
```

- **Server**: Ubuntu Server di **VirtualBox** (Bridged Adapter) lewat **hotspot HP**, menjalankan `server/server.py` (raw TCP, port 5000). IP server dikonfigurasi di `config/server_config.json`.
- **Client**: Aplikasi desktop PySide6 di Windows (serial dongle dibaca via Windows API `GetVolumeInformationW`).
- **Enkripsi dilakukan di sisi client**. Server hanya menerima, menyimpan (tidak ada DB di server), dan meneruskan **ciphertext**. Kunci tidak pernah ada di server.
- **Pertukaran kunci**: X25519 (ECDH). Setiap client punya key pair persisten di `config/identity_keys/<hash>.key`. Public key dikirim ke server, server relay ke peer lain. Shared secret → HKDF(SHA-256, salt=sorted_usernames, info="SecureMessenger:Text:v2") → AES-256-GCM key.

## 4. Teknologi yang Digunakan

| Komponen | Teknologi |
| :--- | :--- |
| Antarmuka desktop | PySide6 (Qt 6) |
| Verifikasi wajah | OpenCV contrib (LBPH Face Recognizer) |
| Enkripsi pesan teks | `cryptography` (AES-256-GCM), Vigenère mandiri |
| Enkripsi file | `cryptography` (ChaCha20-Poly1305) |
| Hash password & KDF | `hashlib.scrypt` (N=16384, r=8, p=1) + HKDF (SHA-256) |
| Steganografi | Pillow + NumPy (LSB) |
| Key exchange | X25519 (ECDH) via `cryptography.hazmat.primitives.asymmetric.x25519` |
| Database | SQLite (lokal, `data/secure_messenger.db`) |
| Komunikasi jaringan | Raw TCP socket (JSON line-based, newline delimiter) |
| Server | Ubuntu Server di VirtualBox (Bridged Adapter) |
| Jaringan | Hotspot HP |
| Dongle (USB) | Windows API `kernel32.GetVolumeInformationW` + `dongle.key` (32 byte random) |

## 5. Alur Penggunaan Aplikasi

1. **Registrasi awal (sekali)**:
   - `python scripts/setup_dongle.py` → colok flashdisk → tulis `dongle.key` (32 byte random) + simpan serial ke `config/device_config.json`.
   - `python scripts/train_wajah.py` → latih LBPH dari `dataset/` → hasil `models/face_model.yml` + `models/face_labels.json`.
   - Jalankan `python main.py` → `LoginWindow` → daftar username/password (disimpan ke SQLite `users` table, hash Scrypt).

2. **Login harian**:
   - Buka aplikasi → `LoginWindow`: masukkan username/password (verifikasi Scrypt vs SQLite).
   - Cek dongle: baca serial flashdisk + hash `dongle.key` → cocokkan dengan `config/device_config.json`.
   - Verifikasi wajah: kamera aktif, tekan SPACE → LBPH distance ≤ threshold (default 70).
   - Jika semua valid → buka `MainWindow` → konek ke server (IP dari `config/server_config.json`).

3. **Chat**:
   - Server mengirim daftar user online (`type: users`).
   - Pilih kontak → X25519 public key exchange otomatis via server relay.
   - Shared key established → `key_established` signal → load history dari SQLite lokal (dekripsi dengan shared key).
   - Kirim pesan: Vigenère → AES-GCM → Base64 (`SM2:...`) → TCP JSON → server broadcast → penerima dekripsi.

4. **Monitoring dongle**: `verify_dongle` saat login; pemantauan berkala di GUI (auto-lock saat dicabut, notif + tutup aplikasi).

## 6. Modul Kriptografi & Cara Kerjanya

### 6.1 Verifikasi Dongle & Pengunci Kunci
- `src/security/dongle.py`: Windows API `GetLogicalDrives` + `GetDriveTypeW` (DRIVE_REMOVABLE=2) + `GetVolumeInformationW` untuk serial number.
- Registrasi (`register_dongle`): generate 32 byte random → tulis ke flashdisk `dongle.key` → simpan `volume_serial`, `key_sha256`, `display_name` ke `config/device_config.json`.
- Verifikasi (`verify_dongle`): cari removable drive dengan serial cocok → baca `dongle.key` → SHA-256 → bandingkan dengan `key_sha256` (constant-time `secrets.compare_digest`).
- `get_dongle_secret()`: mengembalikan 32 byte secret key dari USB (digunakan untuk key derivation).

### 6.2 Login Biometrik
- **Enrollment** (`FaceEnrollment`): 10 sampel wajah (Haar cascade deteksi → resize 200×200 → equalizeHist) → LBPH train → simpan `models/face_model.yml` + `models/face_labels.json` (label "1" → display_name).
- **Verification** (`FaceVerification`): threshold default 70. Deteksi wajah → resize 200×200 → equalizeHist → `recognizer.predict()` → jarak ≤ threshold & label dikenal → valid.

### 6.3 Login Password
- `src/database/db.py`: `hash_password()` → `hashlib.scrypt(password, salt, n=2**14, r=8, p=1, dklen=64)`.
- `create_user()`: simpan `username`, `password_hash` (64 byte), `password_salt` (16 byte) ke tabel `users`.
- `authenticate_user()`: hitung ulang hash dengan salt tersimpan → `hmac.compare_digest` vs DB.

### 6.4 Enkripsi Pesan Teks (Super Enkripsi)
`src/security/encryption.py` → class `TextEncryption`:
1. **Vigenère** (klasik): kunci `KRIPTOGRAFI`, hanya huruf A-Z/a-z digeser, non-huruf biarkan.
2. **AES-256-GCM** (modern): `cryptography.hazmat.primitives.ciphers.aead.AESGCM`.
   - Shared key 32 byte dari X25519+HKDF (lihat 6.7).
   - Nonce 12 byte random (`secrets.token_bytes`).
   - AAD = `b"SecureMessenger:Text:v2"`.
   - Format output: `SM2:` + Base64(nonce || ciphertext+tag).
3. **Dekripsi**: Base64 decode → split nonce/ciphertext → AES-GCM decrypt (verify tag) → Vigenère decrypt.

### 6.5 Enkripsi File
`src/security/file_encryption.py` → class `FileEncryption`:
- **ChaCha20-Poly1305** (lebih cepat di CPU non-AESNI).
- Per-file: salt 16 byte random → HKDF(SHA-256, length=32, salt, info="SecureMessenger:File:v1") → file_key.
- Nonce 12 byte random.
- Plaintext = `len(filename) (2 byte BE) || filename (UTF-8) || file_data`.
- AAD = `b"SecureMessenger:File:v1"`.
- Format output: `SF1:` + Base64(salt || nonce || ciphertext+tag).
- Batas ukuran: 700 KB (karena server JSON line limit ~1M char).

### 6.6 Enkripsi Kolom Database
- SQLite lokal (`data/secure_messenger.db`):
  - `messages`: `id, sender, recipient, ciphertext (SM2:...), created_at`
  - `media_messages`: `id, sender, recipient, filename, ciphertext (SF1:...), metadata (JSON), created_at`
  - `users`: `id, username, password_hash, password_salt, created_at, role, is_active`
- Semua `ciphertext` selalu bentuk terenkripsi. Dekripsi hanya di client saat load history.

### 6.7 Steganografi Gambar
`src/security/steganography.py`:
- **Carrier**: PNG only (lossless).
- **Enkripsi payload**: AES-256-GCM, kunci dari Scrypt(password, salt 16 byte, N=32768, r=8, p=1).
- **Embedding**: LSB (1 bit per channel RGB) → 3 bit per pixel.
- **Header**: 32-bit big-endian panjang payload (byte) di 32 bit pertama.
- **Format output**: `STG1:` + Base64(PNG bytes).
- **Ekstraksi**: baca 32 bit header → hitung payload bits → ekstrak LSB → decrypt AES-GCM.

### 6.8 Pertukaran Kunci X25519 (Key Exchange)
`src/security/identity_keys.py` + `src/network/client.py`:
- Setiap user: X25519 key pair persisten di `config/identity_keys/<sha256(username)>.key` (Raw bytes, dienkripsi dengan kunci turunan dari dongle).
- Koneksi server: kirim `{"type": "register", "username"}` → server ack → kirim `{"type": "public_key", "public_key": base64}`.
- Server relay public key ke semua user online (`type: public_key, username, public_key`).
- Penerima: `X25519PrivateKey.exchange(peer_public_key)` → shared secret 32 byte.
- HKDF: salt = SHA-256(sorted(username1 + "|" + username2)), info = `b"SecureMessenger:Text:v2"`, length=32 → shared AES key.
- Key disimpan di `MessengerClient.shared_keys[peer_username]`.

### 6.9 Hash Chain (Blockchain Sederhana)
**Implementasi lokal hash chain SHA-256 menggunakan Python stdlib dan SQLite.**
- Tabel `blockchain` di `data/secure_messenger.db`: `index_num`, `timestamp`, `data` (JSON), `previous_hash`, `current_hash`.
- **Genesis Block** (index 0): `data={"type": "genesis", "message": "Genesis Block - Mini Secure Chat Blockchain"}`, `prev_hash="0" * 64`.
- **Setiap blok pesan**: `data = {"type": "text_message" | "text_message_received", "sender": "...", "recipient": "...", "message_hash": "sha256(ciphertext)"}`.
- **Hash per blok**: `current_hash = SHA256(previous_hash + canonical_json(data))`.
- **Verifikasi**: `verify_chain()` cek urutan index, `previous_hash` sesuai `current_hash` blok sebelumnya, dan `current_hash` bisa direkomputasi dari data + previous hash.
- **Integrasi**: Setiap pesan terkirim/diterima langsung merecord ke blockchain setelah `save_message()` sukses di `src/ui/windows/main_window.py`.

## 7. Struktur Proyek

```
ProyekKripto/
├── main.py                              # entry point (client PySide6)
├── requirements.txt                     # dependencies
├── README.md
├── AGENTS.md                            # panduan AI agent (sudah di-archived)
├── CLAUDE.md                            # panduan LLM behaviour (sudah di-archived)
├── docs/
│   ├── penjelasan_proyek.md
│   └── PROTOCOL.md
├── server/                              # server berjalan mandiri di Ubuntu
│   └── server.py
├── config/
│   ├── device_config.json               # konfigurasi dongle aktif (key_sha256, dev_mode)
│   ├── server_config.json               # host & port server
│   └── identity_keys/                   # X25519 private keys (PKCS#8 PEM, nama file = sha256(username))
├── src/                                 # paket Python terorganisir
│   ├── __init__.py
│   ├── database/
│   │   ├── __init__.py
│   │   ├── db.py
│   │   └── models.py
│   ├── network/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   └── server_config.py
│   ├── security/
│   │   ├── __init__.py
│   │   ├── blockchain.py
│   │   ├── dongle.py
│   │   ├── dongle_monitor.py
│   │   ├── face_recognition.py
│   │   ├── encryption.py
│   │   ├── file_encryption.py
│   │   ├── identity_keys.py
│   │   └── steganography.py
│   └── ui/
│       ├── __init__.py
│       ├── widgets/
│       │   ├── __init__.py
│       │   ├── chat_widget.py
│       │   ├── message_bubble.py
│       │   ├── camera_widget.py
│       │   └── security_dialog.py
│       └── windows/
│           ├── __init__.py
│           ├── login_window.py
│           ├── register_window.py
│           ├── authentication_window.py
│           ├── main_window.py
│           └── steganography_window.py
├── scripts/
│   ├── setup_dongle.py                  # sekali daftarkan flashdisk
│   └── train_wajah.py                   # sekali latih model wajah
├── tests/
│   ├── test_crypto.py
│   ├── test_blockchain.py
│   ├── test_dongle_monitor.py
│   ├── test_face_verification.py
│   ├── test_file_encryption.py
│   └── test_network.py
├── _archive/                            # file lama/legacy (tidak digunakan langsung oleh main.py)
│   ├── AGENTS.md
│   ├── CLAUDE.md
│   ├── app.py
│   ├── trainer.yml
│   ├── config.json
│   ├── config/text_message.key
│   ├── req.txt
│   ├── setup_dongle.py (asal)
│   ├── train_wajah.py (asal root)
│   └── test_*.py (asumsi untuk referensi)
├── models/
│   ├── face_model.yml
│   └── face_labels.json
├── dataset/
│   └── user1/                           # foto wajah untuk training awal
├── data/
│   └── secure_messenger.db              # database SQLite lokal klien
└── .gitignore
```

## 8. Alur Demo Presentasi

1. Nyalakan **hotspot HP**.
2. Nyalakan laptop server, jalankan VirtualBox Ubuntu Server (Bridged Adapter).
3. Catat IP Ubuntu (`ip a`), perbarui `config/server_config.json` jika perlu, jalankan `python server/server.py` (port 5000).
4. Nyalakan laptop client, colok flashdisk dongle.
5. Jalankan `python main.py`.
6. **Login**: username/password → verifikasi dongle (otomatis) → verifikasi wajah (tekan SPACE).
7. **Chat**: pilih kontak online → tunggu "Encrypted connection established" → kirim pesan.
8. **Tunjukkan enkripsi**: UI menampilkan ciphertext `SM2:...` di bubble; buka SQLite `data/secure_messenger.db` → tabel `messages` → kolom `ciphertext` hanya berisi ciphertext.
9. **Kirim file**: pilih kontak → terenkripsi `SF1:...` → terkirim → penerima download & buka.
10. **Steganografi**: buka menu steganografi → pilih PNG carrier → masukkan pesan + password → simpan stego PNG → kirim sebagai file → penerima ekstrak.
11. **Cabut dongle** (opsional): aplikasi seharusnya terkunci (monitoring berkala di GUI).

**Persiapan demo**: uji hotspot jauh hari (beberapa HP mengaktifkan *client isolation*), latih ulang dataset wajah di ruangan demo, siapkan video rekaman sebagai cadangan.

## 9. Rencana Pengerjaan (Checklist)

- [x] 0. Kerangka proyek: semua file sesuai struktur, fungsi kosong
- [x] 1. Verifikasi dongle + wajah + key exchange ke PySide6
- [x] 2. Jendela chat statis (UI) + sidebar kontak
- [x] 3. Server TCP di Ubuntu (VirtualBox Bridged) + public key relay
- [x] 4. Enkripsi teks (Vigenère + AES-GCM) + database lokal terenkripsi
- [x] 5. Enkripsi file (ChaCha20-Poly1305 + HKDF per file)
- [x] 6. Steganografi gambar (LSB PNG + AES-GCM + Scrypt)
- [x] 7. Hash chain log aktivitas (client verification)
- [x] 8. Login password (Scrypt + salt + SQLite)
- [x] 9. Pengujian end-to-end antar komputer (2 client + server)
- [x] 10. Monitoring dongle berkala di GUI (auto-lock saat dicabut)
- [x] 11. Laporan & persiapan presentasi

## 10. Catatan, Penyederhanaan & Keterbatasan

Bagian ini ditulis jujur agar batas sistem jelas.

- **Kunci bersama per sesi**: X25519 key exchange per pasangan user. Dongle hanya untuk autentikasi fisik, bukan key encryption key.
- **Server tidak tahu isi pesan** karena kunci tidak pernah ada di server. Namun server melihat metadata (pengirim, penerima, waktu, ukuran ciphertext).
- **Transport `tcp://` tanpa TLS**: ciphertext aman (AES-GCM/ChaCha20-Poly1305 authenticated), tetapi metadata terlihat di jaringan, dan belum ada perlindungan replay penuh.
- **Hash chain Implementasi**: Hash chain sederhana menggunakan SHA-256 di SQLite klien. Cukup untuk demonstrasi integritas pada tugas akhir, bukan blockchain cryptocurrency. Hanya mencatat metadata pesan (type, sender, recipient, message_hash dari ciphertext).
- **LBPH tanpa liveness detection**: foto wajah berpotensi lolos. Threshold perlu disesuaikan dengan pencahayaan (default 70).
- **Serial dongle** (Windows API) stabil, tidak berubah saat format (volume serial dibuat ulang tapi `dongle.key` hilang → verifikasi gagal). Keamanan utama: SHA-256 `dongle.key` harus cocok.
- **Vigenère** sangat lemah jika berdiri sendiri. Dipakai hanya sebagai lapisan klasik di bawah AES-GCM untuk memenuhi persyaratan tugas "algoritma klasik + modern".
- **Database lokal**: SQLite di client (`data/secure_messenger.db`), bukan di server. Server stateless (hanya relay). History hanya bisa dibuka di client yang punya shared key.
- **config/device_config.json** berisi kunci turunan dari dongle + serial; **jangan** menyimpan `dev_mode: true` untuk demo (harus `false`).
- **_archive**: Folder berisi file-file legacy yang tidak lagi langsung dipakai oleh `main.py`. File di dalamnya masih tersimpan pada disk, tetapi tidak di-track git (kecuali untuk kepentingan backup/sejarah).
- **Sumber kode** sekarang berada di `src/` (paket Python). Semua import di dalamnya menggunakan awalan `src.` (misal: `from src.security.dongle import verify_dongle`).

## 11. CHANGELOG (ringkasan perubahan terbaru)

```
v1.1 – Refactor struktur folder (2026-12-08)
- Membuat paket `src/` (database, network, security, ui) dan memindahkan semua modul sumber daya di sana.
- Mengupdate semua import path menjadi `from src.xxx import ...`.
- Memindahkan `server.py` ke direktori `server/` agar bisa dijalankan mandiri di Ubuntu.
- Mengarsipkan file lama/legacy ke `_archive/` (AGENTS.md, CLAUDE.md, app.py, trainer.yml, config.json, dll.).
- Menggabungkan `req.txt` ke dalam `requirements.txt` dan mengeliminasi duplikat.
- Memperbarui `.gitignore` untuk mengabaikan `__pycache__/`, `data/*.db`, `config/identity_keys/`, `dongle.key`, `models/*.yml`, `dataset/`, dan `_archive/`.
- Memindahkan skrip pendukung (`setup_dongle.py`, `train_wajah.py`) ke `scripts/`.
- Struktur dokumentasi diperbarui di `docs/` dan `README.md` sesuai layout baru.
- Semua file sistem dan data runtime (`models/`, `dataset/`, `data/`) disimpan di lokasi asli.

v1.0 – State awal proyek (sebelum refactor)
- Struktur awal sesuai `penjelasan_proyek.md` dengan file-file tersebar di root.
- File AI (`AGENTS.md`, `CLAUDE.md`) masih di root.
- Tidak ada paket `src/` maupun direktori `_archive/`.
- Import menggunakan path relativ yang kini sudah diupdate.
```
