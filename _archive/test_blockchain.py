"""Simple test for blockchain hash chain."""
import sys
sys.path.insert(0, ".")

from security.blockchain import (
    init_blockchain_table, create_genesis_block, add_block,
    verify_chain, get_chain, record_outgoing_message
)

def test_basic():
    print("=== TEST 1: Basic chain ===")
    init_blockchain_table()
    # Bersihkan tabel agar test deterministik (tahan lintas run pytest)
    import sqlite3
    from pathlib import Path
    db_path = Path("data/secure_messenger.db")
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.execute("DELETE FROM blockchain")
        conn.commit()
        conn.close()

    genesis = create_genesis_block()
    assert genesis["index"] == 0, "Genesis index harus 0"
    print(f"  Genesis: index={genesis['index']}, hash={genesis['current_hash'][:16]}...")

    block1 = add_block({"type": "text_message", "sender": "Alice", "recipient": "Bob", "message_hash": "abc"})
    assert block1["index"] == 1, "Block 1 index harus 1"
    assert block1["previous_hash"] == genesis["current_hash"], "Previous hash harus hash genesis"
    print(f"  Block 1: index={block1['index']}, prev match={block1['previous_hash'][:12]}...")

    block2 = add_block({"type": "text_message", "sender": "Bob", "recipient": "Alice", "message_hash": "def"})
    assert block2["index"] == 2, "Block 2 index harus 2"
    assert block2["previous_hash"] == block1["current_hash"], "Previous hash harus hash block 1"
    print(f"  Block 2: index={block2['index']}, prev match={block2['previous_hash'][:12]}...")

    valid, errors = verify_chain()
    assert valid, f"Chain seharusnya valid, errors: {errors}"
    print(f"  Chain valid: True")

    chain = get_chain()
    assert len(chain) == 3, f"Harus 3 blok (genesis + 2), ada {len(chain)}"
    print(f"  Total blok: {len(chain)} ✓")
    print("  ✓ TEST 1 PASS\n")


def test_tampering():
    print("=== TEST 2: Tamper detection ===")
    # Chain sudah dibuat di test 1, tapi kita buat dari nol
    import sqlite3
    from pathlib import Path
    db_path = Path("data/secure_messenger.db")
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.execute("DELETE FROM blockchain")
        conn.commit()
        conn.close()

    create_genesis_block()
    block1 = add_block({"type": "text_message", "sender": "Alice", "recipient": "Bob", "message_hash": "abc"})
    block2 = add_block({"type": "text_message", "sender": "Bob", "recipient": "Alice", "message_hash": "def"})

    valid, _ = verify_chain()
    assert valid, "Chain sebelum tamper harus valid"
    print(f"  Chain sebelum tamper: valid={valid} ✓")

    # Ubah data block 1 di SQLite
    import json
    conn = sqlite3.connect(str(db_path))
    conn.execute("UPDATE blockchain SET data = ? WHERE index_num = 1",
                 (json.dumps({"type": "tampered", "sender": "EVE", "recipient": "BOB", "message_hash": "fake"}),))
    conn.commit()
    conn.close()

    valid, _ = verify_chain()
    assert not valid, "Chain setelah tamper harus invalid"
    print(f"  Chain setelah tamper: valid={valid} ✓ (terdeteksi)")
    print("  ✓ TEST 2 PASS (tamper detected)\n")


def test_record_message():
    print("=== TEST 3: record_outgoing_message ===")
    import sqlite3
    from pathlib import Path
    db_path = Path("data/secure_messenger.db")
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.execute("DELETE FROM blockchain")
        conn.commit()
        conn.close()

    create_genesis_block()

    # Simpan pesan dengan ciphertext buatan
    fake_cipher = "SF1:abc123def456ghi789jkl012mno345"
    block = record_outgoing_message("Alice", "Bob", fake_cipher)
    assert block is not None, "Block harus dibuat"
    assert block["data"]["type"] == "text_message"
    assert block["data"]["sender"] == "Alice"
    assert block["data"]["recipient"] == "Bob"

    # Cek hash berasal dari ciphertext
    import hashlib
    expected_hash = hashlib.sha256(fake_cipher.encode("utf-8")).hexdigest()
    assert block["data"]["message_hash"] == expected_hash, "Message hash harus dari ciphertext"
    print(f"  record_outworking: block index={block['index']}, message_hash cocok ✓")

    valid, _ = verify_chain()
    assert valid, "Chain harus valid setelah record"
    print(f"  Chain valid: True ✓")
    print("  ✓ TEST 3 PASS\n")


if __name__ == "__main__":
    test_basic()
    test_tampering()
    test_record_message()
    print("SEMUA TEST LUAS PASS ✓")
