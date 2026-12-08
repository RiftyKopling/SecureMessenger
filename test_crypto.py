"""
Unit tests for pure crypto functions.

Tests:
- Vigenère cipher round-trip
- TextEncryption (Vigenère + AES-GCM) round-trip
- FileEncryption (ChaCha20-Poly1305) round-trip
- Steganography (LSB PNG + AES-GCM) round-trip
"""

import tempfile
from pathlib import Path

import pytest

from security.encryption import TextEncryption
from security.file_encryption import FileEncryption
from security.steganography import encode_image, decode_image, CapacityError


# Shared test key (32 bytes for AES-256 / ChaCha20-Poly1305)
TEST_KEY = b"0" * 32

# Test password for steganography (string, not bytes)
TEST_PASSWORD = "0" * 32


class TestVigenere:
    """Test classical Vigenère cipher."""

    def test_encrypt_decrypt_ascii(self):
        """Vigenère encrypt/decrypt preserves ASCII text."""
        te = TextEncryption()
        plaintext = "Hello World!"
        classical = te._vigenere_encrypt(plaintext)
        decrypted = te._vigenere_decrypt(classical)
        assert decrypted == plaintext

    def test_encrypt_decrypt_mixed_case(self):
        """Vigenère handles mixed case correctly."""
        te = TextEncryption()
        plaintext = "Secure Messenger 2026"
        classical = te._vigenere_encrypt(plaintext)
        decrypted = te._vigenere_decrypt(classical)
        assert decrypted == plaintext

    def test_encrypt_decrypt_non_alpha_preserved(self):
        """Non-alphabetic characters are preserved unchanged."""
        te = TextEncryption()
        plaintext = "Test 123! @#$%^&*()"
        classical = te._vigenere_encrypt(plaintext)
        # Check non-alpha chars are unchanged
        for i, ch in enumerate(plaintext):
            if not (ch.isalpha() and ch.isascii()):
                assert classical[i] == ch
        decrypted = te._vigenere_decrypt(classical)
        assert decrypted == plaintext

    def test_empty_string(self):
        """Empty string raises ValueError in full encrypt, but classical handles it."""
        te = TextEncryption()
        assert te._vigenere_encrypt("") == ""
        assert te._vigenere_decrypt("") == ""


class TestTextEncryption:
    """Test super encryption: Vigenère + AES-256-GCM."""

    def test_encrypt_decrypt_roundtrip(self):
        """Full encrypt/decrypt round-trip with valid key."""
        te = TextEncryption()
        plaintext = "Pesan rahasia Secure Messenger"
        ciphertext = te.encrypt(plaintext, TEST_KEY)
        assert ciphertext.startswith("SM2:")
        decrypted = te.decrypt(ciphertext, TEST_KEY)
        assert decrypted == plaintext

    def test_encrypt_decrypt_unicode(self):
        """Handles Unicode text (Indonesian, emoji, etc.)."""
        te = TextEncryption()
        plaintext = "Halo 🌟 Selamat datang di Secure Messenger!"
        ciphertext = te.encrypt(plaintext, TEST_KEY)
        decrypted = te.decrypt(ciphertext, TEST_KEY)
        assert decrypted == plaintext

    def test_encrypt_decrypt_long_text(self):
        """Handles long text messages."""
        te = TextEncryption()
        plaintext = "A" * 5000
        ciphertext = te.encrypt(plaintext, TEST_KEY)
        decrypted = te.decrypt(ciphertext, TEST_KEY)
        assert decrypted == plaintext

    def test_wrong_key_fails(self):
        """Decryption with wrong key raises ValueError."""
        te = TextEncryption()
        plaintext = "Test message"
        ciphertext = te.encrypt(plaintext, TEST_KEY)
        wrong_key = b"1" * 32
        with pytest.raises(ValueError):
            te.decrypt(ciphertext, wrong_key)

    def test_corrupted_ciphertext_fails(self):
        """Tampered ciphertext raises ValueError."""
        te = TextEncryption()
        plaintext = "Test message"
        ciphertext = te.encrypt(plaintext, TEST_KEY)
        # Corrupt the base64 payload
        corrupted = "SM2:" + ciphertext[4:-1] + "X"
        with pytest.raises(ValueError):
            te.decrypt(corrupted, TEST_KEY)

    def test_invalid_prefix_fails(self):
        """Non-SM2 prefix raises ValueError."""
        te = TextEncryption()
        with pytest.raises(ValueError):
            te.decrypt("XX:invalid", TEST_KEY)

    def test_invalid_key_type_fails(self):
        """Non-bytes key raises TypeError."""
        te = TextEncryption()
        with pytest.raises(TypeError):
            te.encrypt("test", "not bytes")

    def test_invalid_key_length_fails(self):
        """Wrong key length raises ValueError."""
        te = TextEncryption()
        with pytest.raises(ValueError):
            te.encrypt("test", b"short")

    def test_empty_plaintext_fails(self):
        """Empty plaintext raises ValueError."""
        te = TextEncryption()
        with pytest.raises(ValueError):
            te.encrypt("", TEST_KEY)


class TestFileEncryption:
    """Test file encryption: ChaCha20-Poly1305."""

    def test_encrypt_decrypt_roundtrip(self):
        """Full encrypt/decrypt round-trip for files."""
        fe = FileEncryption()
        with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
            f.write(b"File content untuk dienkripsi")
            temp_path = f.name

        try:
            encrypted = fe.encrypt_file(temp_path, TEST_KEY)
            assert encrypted.startswith("SF1:")
            filename, decrypted = fe.decrypt_file(encrypted, TEST_KEY)
            assert filename == Path(temp_path).name
            assert decrypted == b"File content untuk dienkripsi"
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_encrypt_decrypt_binary(self):
        """Handles binary file content."""
        fe = FileEncryption()
        with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
            f.write(bytes(range(256)) * 10)  # 2560 bytes binary
            temp_path = f.name

        try:
            encrypted = fe.encrypt_file(temp_path, TEST_KEY)
            filename, decrypted = fe.decrypt_file(encrypted, TEST_KEY)
            assert decrypted == bytes(range(256)) * 10
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_encrypt_decrypt_large_file(self):
        """Handles files up to MAX_FILE_SIZE."""
        fe = FileEncryption()
        # ~500KB
        content = b"X" * 500_000
        with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
            f.write(content)
            temp_path = f.name

        try:
            encrypted = fe.encrypt_file(temp_path, TEST_KEY)
            filename, decrypted = fe.decrypt_file(encrypted, TEST_KEY)
            assert decrypted == content
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_wrong_key_fails(self):
        """Decryption with wrong key raises ValueError."""
        fe = FileEncryption()
        with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
            f.write(b"test content")
            temp_path = f.name

        try:
            encrypted = fe.encrypt_file(temp_path, TEST_KEY)
            wrong_key = b"1" * 32
            with pytest.raises(ValueError):
                fe.decrypt_file(encrypted, wrong_key)
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_corrupted_ciphertext_fails(self):
        """Tampered file ciphertext raises ValueError."""
        fe = FileEncryption()
        with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
            f.write(b"test content")
            temp_path = f.name

        try:
            encrypted = fe.encrypt_file(temp_path, TEST_KEY)
            # Corrupt the base64 payload
            corrupted = "SF1:" + encrypted[4:-1] + "X"
            with pytest.raises(ValueError):
                fe.decrypt_file(corrupted, TEST_KEY)
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_invalid_prefix_fails(self):
        """Non-SF1 prefix raises ValueError."""
        fe = FileEncryption()
        with pytest.raises(ValueError):
            fe.decrypt_file("XX:invalid", TEST_KEY)


class TestSteganography:
    """Test LSB steganography with AES-GCM encryption."""

    def test_encode_decode_roundtrip(self):
        """Encode/decode round-trip with PNG carrier."""
        message = "Pesan tersembunyi dalam gambar"
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            carrier_path = f.name

        try:
            # Create a simple carrier image (need to generate one)
            from PIL import Image
            img = Image.new('RGB', (200, 200), color='white')
            img.save(carrier_path, 'PNG')

            output_path = carrier_path + "_stego.png"
            encode_image(carrier_path, message, TEST_PASSWORD, output_path)
            decoded = decode_image(output_path, TEST_PASSWORD)
            assert decoded == message
        finally:
            Path(carrier_path).unlink(missing_ok=True)
            Path(carrier_path + "_stego.png").unlink(missing_ok=True)

    def test_capacity_error(self):
        """Message too large for carrier raises CapacityError."""
        # Tiny carrier (1x1 pixel = 3 bytes capacity)
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            carrier_path = f.name
        from PIL import Image
        Image.new('RGB', (1, 1), color='white').save(carrier_path, 'PNG')

        try:
            message = "A" * 100  # Too large
            with pytest.raises(CapacityError):
                encode_image(carrier_path, message, TEST_PASSWORD, carrier_path + "_stego.png")
        finally:
            Path(carrier_path).unlink(missing_ok=True)

    def test_wrong_key_fails(self):
        """Decoding with wrong key raises DecryptionError."""
        message = "Test message"
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            carrier_path = f.name
        from PIL import Image
        Image.new('RGB', (200, 200), color='white').save(carrier_path, 'PNG')

        try:
            output_path = carrier_path + "_stego.png"
            encode_image(carrier_path, message, TEST_PASSWORD, output_path)
            wrong_password = "1" * 32
            from security.steganography import DecryptionError
            with pytest.raises(DecryptionError):
                decode_image(output_path, wrong_password)
        finally:
            Path(carrier_path).unlink(missing_ok=True)
            Path(carrier_path + "_stego.png").unlink(missing_ok=True)

    def test_no_message_error(self):
        """Decoding clean carrier (no hidden message) raises NoMessageError."""
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            carrier_path = f.name
        from PIL import Image
        Image.new('RGB', (200, 200), color='white').save(carrier_path, 'PNG')

        try:
            from security.steganography import NoMessageError
            with pytest.raises(NoMessageError):
                decode_image(carrier_path, TEST_PASSWORD)
        finally:
            Path(carrier_path).unlink(missing_ok=True)


class TestDatabase:
    """Test database password hashing (Scrypt)."""

    def test_hash_password_deterministic_with_salt(self):
        """Same password + same salt = same hash."""
        from database.db import hash_password
        salt = b"0" * 16
        h1, s1 = hash_password("password123", salt)
        h2, s2 = hash_password("password123", salt)
        assert h1 == h2
        assert s1 == s2

    def test_hash_password_different_salt_different_hash(self):
        """Same password + different salt = different hash."""
        from database.db import hash_password
        h1, _ = hash_password("password123", b"0" * 16)
        h2, _ = hash_password("password123", b"1" * 16)
        assert h1 != h2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])