"""
Simple Blockchain (Hash Chain) for Mini Secure Chat.

Fitur:
- SHA-256 hash chain stored dalam SQLite yang sudah ada.
- Tidak ada mining, proof-of-work, atau konsensus distribusi.
- Cukup untuk demonstrasi integritas pesan pada tugas akhir.

Struktur blok:
{
    "index": 1,
    "timestamp": "...",
    "data": {
        "type": "text_message",
        "sender": "user_a",
        "recipient": "user_b",
        "message_hash": "sha256(ciphertext)"
    },
    "previous_hash": "...",
    "current_hash": "..."
}

Tidak disimpan plaintext pesan. Hanya hash ciphertext.
"""

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from datetime import datetime, timezone

# === KONFIGURASI ===

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "secure_messenger.db"

BLOCKCHAIN_TABLE = "blockchain"

# === HASHING ===

def calculate_hash(block_data: dict, previous_hash: str) -> str:
    """
    Menghitung SHA-256 dari data blok + previous hash.
    Data diserialisasi dengan canonical JSON (sort_keys=True)
    agar hasil hash konsisten setiap kali dijalankan.
    """
    serialized = json.dumps(
        {"previous_hash": previous_hash, "data": block_data},
        sort_keys=True,
        separators=(",", ":")  # tanpa spasi untuk konsistensi
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# === DATABASE HELPER ===

# Global lock for thread-safe blockchain writes (multiple processes/threads)
import threading
_blockchain_lock = threading.Lock()

def get_connection():
    """Koneksi SQLite thread-safe."""
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_blockchain_table():
    """Buat tabel blockchain jika belum ada. Tambah UNIQUE constraint untuk index_num."""
    with get_connection() as connection:
        connection.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {BLOCKCHAIN_TABLE} (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                index_num   INTEGER NOT NULL UNIQUE,
                timestamp   TEXT    NOT NULL,
                data        TEXT    NOT NULL,
                previous_hash TEXT NOT NULL,
                current_hash  TEXT    NOT NULL
            )
        """
        )
        connection.commit()

        # Clean up any existing duplicate index_num (keep first, delete rest)
        connection.execute(
            f"""
            DELETE FROM {BLOCKCHAIN_TABLE}
            WHERE id NOT IN (
                SELECT MIN(id) FROM {BLOCKCHAIN_TABLE} GROUP BY index_num
            )
        """
        )
        connection.commit()


def _row_to_block(row: sqlite3.Row) -> dict:
    """Konversi baris SQLite ke dict Python."""
    return {
        "index": row["index_num"],
        "timestamp": row["timestamp"],
        "data": json.loads(row["data"]),
        "previous_hash": row["previous_hash"],
        "current_hash": row["current_hash"],
    }


def _block_to_row(block: dict) -> tuple:
    """Konversi dict Python ke tuple untuk INSERT."""
    data_json = json.dumps(block["data"], sort_keys=True)
    return (
        block["index"],
        block["timestamp"],
        data_json,
        block["previous_hash"],
        block["current_hash"],
    )


# === MERKLE/CHAIN OPERATIONS ===

def create_genesis_block() -> dict:
    """Membuat blok pertama (Genesis Block) jika blockchain masih kosong."""
    timestamp = datetime.fromtimestamp(
        time.time(), tz=timezone.utc
    ).isoformat()

    data = {
        "type": "genesis",
        "message": "Genesis Block - Mini Secure Chat Blockchain"
    }

    previous_hash = "0" * 64  # Hash nol untuk blok pertama
    current_hash = calculate_hash(data, previous_hash)

    block = {
        "index": 0,
        "timestamp": timestamp,
        "data": data,
        "previous_hash": previous_hash,
        "current_hash": current_hash,
    }

    _save_block(block)
    return block


def get_last_block() -> dict | None:
    """Ambil blok terakhir dari database."""
    with get_connection() as connection:
        row = connection.execute(
            f"SELECT * FROM {BLOCKCHAIN_TABLE} ORDER BY index_num DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return _row_to_block(row)


def add_block(data: dict) -> dict:
    """
    Menambahkan blok baru ke rantai.

    Args:
        data: dict berisi metadata pesan, misal:
            {
                "type": "text_message",
                "sender": "user_a",
                "recipient": "user_b",
                "message_hash": "sha256_ciphertext"
            }

    Returns:
        dict blok yang baru dibuat.
    """
    # Use threading lock for same-process, BEGIN IMMEDIATE for cross-process
    with _blockchain_lock:
        connection = get_connection()
        try:
            # BEGIN IMMEDIATE: SQLite write lock — blocks other writers until COMMIT
            connection.execute("BEGIN IMMEDIATE")
            # Re-read last block from same connection so state is consistent
            row = connection.execute(
                f"SELECT * FROM {BLOCKCHAIN_TABLE} ORDER BY index_num DESC LIMIT 1"
            ).fetchone()
            last_block = _row_to_block(row) if row else None
            index = (last_block["index"] + 1) if last_block else 0
            previous_hash = last_block["current_hash"] if last_block else "0" * 64

            timestamp = datetime.fromtimestamp(
                time.time(), tz=timezone.utc
            ).isoformat()

            current_hash = calculate_hash(data, previous_hash)

            block = {
                "index": index,
                "timestamp": timestamp,
                "data": data,
                "previous_hash": previous_hash,
                "current_hash": current_hash,
            }

            # Insert directly via connection (already inside transaction)
            connection.execute(
                f"""
                INSERT INTO {BLOCKCHAIN_TABLE}
                    (index_num, timestamp, data, previous_hash, current_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                _block_to_row(block),
            )
            connection.commit()
            return block
        except Exception as e:
            try:
                connection.rollback()
            except Exception:
                pass
            raise
        finally:
            connection.close()


def _save_block(block: dict) -> None:
    """Simpan blok ke SQLite dalam transaksi atomik."""
    connection = get_connection()
    try:
        # Genesis block only → no need for BEGIN IMMEDIATE, single writer path
        with connection:
            connection.execute(
                f"""
                INSERT INTO {BLOCKCHAIN_TABLE}
                    (index_num, timestamp, data, previous_hash, current_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                _block_to_row(block),
            )
    finally:
        connection.close()


def get_chain() -> list[dict]:
    """Ambil seluruh blok dari database sesuai urutan index."""
    with get_connection() as connection:
        rows = connection.execute(
            f"SELECT * FROM {BLOCKCHAIN_TABLE} ORDER BY index_num ASC"
        ).fetchall()
    return [_row_to_block(r) for r in rows]


def verify_chain() -> tuple[bool, list[dict] | None]:
    """
    Memverifikasi integritas seluruh rantai.

    Return:
        (True,  None)                   -> chain valid
        (False, [list_blok_kerusakan])  -> chain tidak valid
    """
    chain = get_chain()
    if not chain:
        # Jika belum ada blok (hanya genesis belum dibuat), anggap valid
        return True, None

    errors = []

    for i, block in enumerate(chain):
        # 1. Cek index berurutan
        expected_index = i
        if block["index"] != expected_index:
            errors.append(
                f"Block {expected_index}: index {block['index']} tidak sesuai"
            )

        # 2. Cek hash previous sesuai dengan current_hash blok sebelumnya
        if i > 0:
            prev_block = chain[i - 1]
            if block["previous_hash"] != prev_block["current_hash"]:
                errors.append(
                    f"Block {block['index']}: previous_hash tidak sesuai dengan current_hash blok sebelumnya"
                )

        # 3. Verifikasi current_hash bisa di-recompute dan cocok
        # Recompute: hitung hash dari data block + previous_hash
        recomputed = calculate_hash(block["data"], block["previous_hash"])
        if block["current_hash"] != recomputed:
            errors.append(
                f"Block {block['index']}: current_hash tidak valid (recompute mismatch). "
                f"Expected: {recomputed}, Got: {block['current_hash']}"
            )

    if errors:
        return False, chain
    return True, None


# === INTEGRASI DENGAN PESAN ===

def record_outgoing_message(sender: str, recipient: str, ciphertext: str) -> dict | None:
    """
    Catat aktivitas pesan ke blockchain setelah pesan berhasil dikirim.

    Args:
        sender: username pengirim
        recipient: username penerima
        ciphertext: ciphertext pesan (sudah terenkripsi)

    Returns:
        dict blok yang dibuat, atau None jika gagal.
    """
    import os

    # Hitung hash dari ciphertext (bukan plaintext!)
    message_hash = hashlib.sha256(ciphertext.encode("utf-8")).hexdigest()

    data = {
        "type": "text_message",
        "sender": sender,
        "recipient": recipient,
        "message_hash": message_hash,
    }

    try:
        block = add_block(data)
        return block
    except Exception as e:
        print(f"[BLOCKCHAIN] Gagal merecord pesan: {e}")
        return None


def record_incoming_message(sender: str, recipient: str, ciphertext: str) -> dict | None:
    """
    Catat aktivitas pesan yang diterima ke blockchain.
    Hanya catat jika pesan dari luar (notifikasi incoming).

    Args:
        sender: username pengirim
        recipient: username penerima (biasanya self.username)
        ciphertext: ciphertext pesan

    Returns:
        dict blok atau None.
    """
    import os

    message_hash = hashlib.sha256(ciphertext.encode("utf-8")).hexdigest()

    data = {
        "type": "text_message_received",
        "sender": sender,
        "recipient": recipient,
        "message_hash": message_hash,
    }

    try:
        block = add_block(data)
        return block
    except Exception as e:
        print(f"[BLOCKCHAIN] Gagal merecord incoming: {e}")
        return None


# === DEMO/TAMPLERING ===

def demo_tampering():
    """
    Demonstrasi bagaimana verifikasi mendeteksi perubahan data.

    Langkah:
    1. Buat rantai dengan Genesis + 2 pesan.
    2. Jalankan verify_chain() -> seharusnya VALID.
    3. Ubah data di SQLite secara manual (seperti block index 1).
    4. Jalankan verify_chain() lagi -> seharusnya INVALID.
    """
    print("=== DEMO: Blockchain Tamper Detection ===\n")

    # Bersihkan dan mulai dari nol
    with get_connection() as conn:
        conn.execute(f"DELETE FROM {BLOCKCHAIN_TABLE}")
        conn.commit()

    # Buat Genesis
    create_genesis_block()
    chain_before = get_chain()
    valid, _ = verify_chain()
    print(f"Setelah genesis: valid={valid}, jumlah blok={len(chain_before)}")
    for b in chain_before:
        print(f"  Block {b['index']}: hash={b['current_hash'][:16]}...")

    # Tambahkan 2 pesan buatan
    # Pesan A (ciphertext buatan)
    fake_cipher_A = "SF1:abc123def456"
    record_outgoing_message("Alice", "Bob", fake_cipher_A)

    fake_cipher_B = "SF1:ghi789jkl012"
    record_outgoing_message("Alice", "Bob", fake_cipher_B)

    chain_after = get_chain()
    valid, _ = verify_chain()
    print(f"\nSetelah 2 pesan: valid={valid}, jumlah blok={len(chain_after)}")
    for b in chain_after:
        print(f"  Block {b['index']}: data={b['data']}, prev={b['previous_hash'][:16]}..., curr={b['current_hash'][:16]}...")

    # === TAMPERING MANUAL ===
    print("\n--- MENYELESAIKAN DATA BLOCK DI INDEX 1 ---")
    with get_connection() as conn:
        # Ambil isi block index 1
        row = conn.execute(
            f"SELECT data FROM {BLOCKCHAIN_TABLE} WHERE index_num = 1"
        ).fetchone()
        if row:
            # Ubah data menjadi sesuatu yang berbeda
            original_data = json.loads(row[0])
            print(f"  Data asli block 1: {original_data}")
            # Tulis data palsu langsung ke SQLite
            conn.execute(
                f"UPDATE {BLOCKCHAIN_TABLE} SET data = ? WHERE index_num = 1",
                (json.dumps({"type": "tampered", "sender": "EVE", "recipient": "BOB", "message_hash": "fake"}),),
            )
            conn.commit()

    # Cek lagi
    valid, failed_chain = verify_chain()
    print(f"\nSetelah diubah data block 1: valid={valid}")

    if not valid and failed_chain:
        tampered_block = next(b for b in failed_chain if b["index"] == 1)
        print(f"  Block 1 data kini: {tampered_block['data']}")

    print("\n=== Selesai Demo ===")


if __name__ == "__main__":
    # Jalankan demo saat dijalankan langsung
    init_blockchain_table()
    print("Tabel blockchain siap.\n")

    # Genesis
    create_genesis_block()
    print("Genesis block dibuat.\n")

    # Demo fungsi
    demo_tampering()