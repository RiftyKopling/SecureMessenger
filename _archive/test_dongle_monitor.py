"""Simple test for dongle monitor module."""
import sys
sys.path.insert(0, ".")

from security.dongle_monitor import get_dongle_monitor
from security.dongle import verify_dongle


def test_basic():
    print("=== Test 1: Initialize monitor ===")
    monitor = get_dongle_monitor()
    assert monitor is not None
    print("  OK Monitor terinisialisasi")

    print("=== Test 2: verify_dongle ===")
    result = verify_dongle()
    print(f"  OK Result: valid={result.get('valid')}, message={result.get('message')}")

    print("=== Test 3: Signal names ===")
    assert hasattr(monitor, 'dongle_present')
    assert hasattr(monitor, 'dongle_removed')
    assert hasattr(monitor, 'dongle_restored')
    assert hasattr(monitor, 'session_ended')
    print("  OK Semua signal tersedia")

    print("=== Test 4: start/stop ===")
    monitor.start()
    print("  OK start() berhasil")
    monitor.stop()
    print("  OK stop() berhasil")

    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    test_basic()
