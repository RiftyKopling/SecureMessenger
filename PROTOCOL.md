# PROTOCOL.md — Format Komunikasi & Data

Semua pesan TCP berupa **JSON teks (UTF-8)**, berakhir dengan newline (`\n`). Semua data biner dikirim sebagai **Base64**. Server: `tcp://<ip>:5000`.

Prinsip: **client yang mengenkripsi/mendekripsi**. Server tidak pernah memegang kunci, hanya meneruskan ciphertext.

---

## 1. Pesan Client → Server

### register (pertama kali terhubung)
```json
{"type": "register", "username": "rifty"}
```

### public_key (setelah register)
```json
{"type": "public_key", "public_key": "base64_x25519_pubkey"}
```

### message (pesan teks terenkripsi)
`ciphertext` = format `SM2:` = Base64(nonce(12B) || AES-GCM(ciphertext+tag)) setelah Vigenère.
```json
{"type": "message", "recipient": "bob", "ciphertext": "SM2:...", "group_id": null, "msg_id": null}
```
- `group_id` & `msg_id` hanya untuk grup; untuk DM dikosongkan/null.

### file (file terenkripsi)
`ciphertext` = format `SF1:` = Base64(salt(16B) || nonce(12B) || ChaCha20-Poly1305(ciphertext+tag)).
```json
{"type": "file", "recipient": "bob", "ciphertext": "SF1:...", "group_id": null, "msg_id": null}
```

### create_group
```json
{"type": "create_group", "name": "Kelompok Kripto", "members": ["alice", "bob", "carol"]}
```

---

## 2. Pesan Server → Client

### registered (balasan register)
```json
{"type": "registered", "username": "rifty"}
```

### public_key (relay dari user lain)
```json
{"type": "public_key", "username": "bob", "public_key": "base64_x25519_pubkey"}
```

### users (daftar online, dikirim ke semua setelah register)
```json
{"type": "users", "users": ["alice", "bob", "carol"]}
```

### message (broadcast pesan teks)
```json
{"type": "message", "sender": "alice", "ciphertext": "SM2:...", "group_id": "abc123", "msg_id": "xyz"}
```

### file (broadcast file)
```json
{"type": "file", "sender": "alice", "ciphertext": "SF1:...", "group_id": "abc123", "msg_id": "xyz"}
```

### sent (ack ke pengirim pesan/file DM)
```json
{"type": "sent", "recipient": "bob"}
```

### file_sent (ack ke pengirim file DM)
```json
{"type": "file_sent", "recipient": "bob"}
```

### groups (daftar grup milik user)
```json
{"type": "groups", "groups": [{"id": "abc123", "name": "Kelompok Kripto", "owner": "alice", "members": ["alice","bob"]}]}
```

### error
```json
{"type": "error", "message": "User offline"}
```

---

## 3. Database SQLite (Client — `data/secure_messenger.db`)

```sql
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash BLOB NOT NULL,
    password_salt BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    role TEXT DEFAULT 'user',
    is_active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    ciphertext TEXT NOT NULL,          -- SM2:...
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS media_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    filename TEXT NOT NULL,
    ciphertext TEXT NOT NULL,          -- SF1:...
    metadata TEXT,                     -- JSON opsional
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS group_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL,
    msg_id TEXT NOT NULL,
    kind TEXT NOT NULL,                -- 'text' | 'file'
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    filename TEXT,
    ciphertext TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS blockchain (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    index_num INTEGER NOT NULL UNIQUE,
    timestamp TEXT NOT NULL,
    data TEXT NOT NULL,                -- JSON kanonik
    previous_hash TEXT NOT NULL,
    current_hash TEXT NOT NULL
);
```

- Semua `ciphertext` kolom **hanya** berisi ciphertext (Base64). Server **tidak** memiliki database.

---

## 4. Hash Chain (Blockchain Sederhana) — Tabel `blockchain` di `data/secure_messenger.db`

Struktur blok:
```json
{
  "index": 0,
  "timestamp": "2026-12-08T12:00:00+00:00",
  "data": {
    "type": "genesis",
    "message": "Genesis Block - Mini Secure Chat Blockchain"
  },
  "previous_hash": "0000...00",
  "current_hash": "sha256(...)"
}
```

Blok pesan:
```json
{
  "type": "text_message" | "text_message_received",
  "sender": "alice",
  "recipient": "bob",
  "message_hash": "sha256_hex(ciphertext)"
}
```

Aturan:
- Blok 0 (genesis): `data = {...}`, `previous_hash = "0"*64`.
- Hash per blok: `current_hash = SHA256(previous_hash + canonical_json({"previous_hash": prev, "data": data}))`.
- Verifikasi: urutan `index`, `previous_hash` == `current_hash` blok sebelumnya, `current_hash` bisa direkomputasi.

---

## 5. Manajemen Kunci

### X25519 Identity Keys
- Tiap user: key pair persisten di `config/identity_keys/<sha256(username)>.key` (32 byte raw, dienkripsi AES-GCM dengan kunci turunan dongle).
- File disimpan: `nonce(12B) || ciphertext`.
- Kunci turunan: `HKDF(SHA256, salt=SHA256(username.lower()), info="SecureMessenger:IdentityStorage:v1")` dari `dongle_secret`.

### Shared Key (per pasangan user)
- Setelah pertukaran public key: `shared_secret = X25519PrivateKey.exchange(peer_public)`.
- Salt HKDF: `SHA256(sorted(username1 + "|" + username2))`.
- Info: `b"SecureMessenger:Text:v2"`.
- Derived key 32B → AES-256-GCM key untuk teks.

### File Key (per file)
- Salt 16B acak per file.
- `HKDF(SHA256, length=32, salt, info="SecureMessenger:File:v1")` dari shared key → file key.
- ChaCha20-Poly1305 (nonce 12B acak).

### Stego Password Key
- Scrypt(N=32768, r=8, p=1, dklen=32, salt=16B) dari password → AES-256-GCM key.

---

## 6. Urutan Kerja Enkripsi (Kirim → Terima)

| Jenis | Kirim (Client) | Terima (Client) |
| :--- | :--- | :--- |
| **text** | Vigenère(KRIPTOGRAFI) → AES-256-GCM(shared_key, nonce12, AAD) → Base64 + prefix `SM2:` | Base64 decode → split nonce/ciphertext → AES-GCM decrypt(verify tag) → Vigenère decrypt |
| **file** | Salt16 + Nonce12 + ChaCha20-Poly1305(file_key, AAD) → Base64 + prefix `SF1:` | Base64 decode → split salt/nonce/ciphertext → HKDF(shared, salt) → file_key → ChaCha20-Poly1305 decrypt → parse filename + data |
| **stego** | Teks → AES-GCM(Scrypt(pwd), nonce12, AAD) → LSB embed PNG (header 32-bit length) → Base64 + prefix `STG1:` | Base64 decode → load PNG → extract 32-bit len → extract payload bits → bytes → AES-GCM decrypt → plaintext |

---

## 7. Catatan Perbedaan vs PROTOCOL.md Lama

| Aspek | Lama (PROTOCOL.md) | Baru (Implementasi Aktual) |
| :--- | :--- | :--- |
| Transport | WebSocket `ws://ip:8765` | Raw TCP `tcp://ip:5000` (JSON line) |
| Text cipher | Fernet(Vigenère) | AES-256-GCM(Vigenère) — prefix `SM2:` |
| File cipher | AES-GCM | ChaCha20-Poly1305 — prefix `SF1:` |
| Image type | `image` (stego) | Stego dikirim sebagai **file** (`SF1:` PNG), bukan type terpisah |
| DB Server | `server/chat.db` | **Tidak ada** DB di server; client pakai `data/secure_messenger.db` |
| Keys storage | `keys.enc` (Fernet+AES key) | X25519 identity di `config/identity_keys/` + HKDF per pasangan |
| Hash chain | Tabel `chain` di server | Tabel `blockchain` di client |
| Group messages | Tidak ada | `group_messages` table, broadcast per anggota dengan key pairwise |
| Auth | `hello` | `register` + `public_key` |
| ACK | `ack` + `block_hash` | `sent` / `file_sent` (DM), grup tanpa ack eksplisit |

---

## 8. Contoh Alur Koneksi

1. Client A connect → kirim `register` → server ack `registered` + `users` list.
2. Client A kirim `public_key` → server relay ke semua online.
3. Client B terima `public_key` A → hitung shared key → simpan di `shared_keys["A"]`.
4. Client A kirim `message` ke B (ciphertext `SM2:`) → server forward ke B.
5. B terima `message` → decrypt dengan shared key `shared_keys["A"]`.
6. Simpan ke lokal DB + record ke blockchain.
