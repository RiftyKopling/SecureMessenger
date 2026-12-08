"""
USB Dongle Periodic Monitoring Module for Mini Secure Chat.

Fungsi:
- Memeriksa keberadaan USB dongle secara berkala menggunakan QTimer.
- Interval: setiap 3 detik.
- Jika dongle tidak terdeteksi → emit session_ended dan hentikan aplikasi.
- Tidak ada grace period (cek langsung invalid jika tidak terdeteksi).
- Timer berhenti saat logout, MainWindow ditutup, atau sesi berakhir.
- Hanya memeriksa ketika user sudah login dan berada dalam sesi aplikasi.

Tidak boleh:
- Menggunakan while True.
- Menggunakan time.sleep() di GUI thread.
- Membuat timer sebelum autentikasi selesai.
- Menambah dependency baru.
- Grace period lebih dari 0 detik.
"""

import ctypes
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from src.security.dongle import verify_dongle


class DongleMonitor(QObject):
    """
    Monitor periodik keberadaan USB dongle.

    Signals:
        dongle_valid: Emitted when dongle detected.
        dongle_invalid: Emitted when dongle not detected (session ended).
        session_ended: Emitted when session terminated due to missing dongle.
    """

    dongle_valid = Signal()
    dongle_invalid = Signal()
    session_ended = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer()
        self._timer.setInterval(3000)  # 3 detik sekali
        self._timer.timeout.connect(self._on_timer)

        self._is_monitoring = False
        self._dongle_was_present = False

    def start(self):
        """Mulai monitoring setelah login berhasil."""
        if self._is_monitoring:
            return

        self._is_monitoring = True
        self._timer.start()

        # Pemeriksaan langsung saat monitoring dimulai
        self._check_dongle()


    def stop(self):
        """Hentikan monitoring saat logout atau sesi berakhir."""
        self._is_monitoring = False
        self._timer.stop()


    def _on_timer(self):
        """Dipanggil setiap 3 detik oleh QTimer."""
        if not self._is_monitoring:
            return

        self._check_dongle()


    def _check_dongle(self):
        """Memeriksa apakah dongle masih tersedia."""
        try:
            result = verify_dongle()
            is_present = result.get("valid", False)
        except Exception:
            is_present = False

        self._dongle_was_present = is_present

        if is_present:
            self.dongle_valid.emit()
            return

        # Dongle hilang: hentikan timer agar signal tidak berulang
        self.stop()

        self.dongle_invalid.emit()
        self.session_ended.emit()


def start_dongle_monitoring():
    """
    Panggil setelah login berhasil dan MainWindow terbuka.
    Memulai monitoring periodik dongle.
    """
    monitor = get_dongle_monitor()
    monitor.start()


def stop_dongle_monitoring():
    """Panggil saat logout atau closeEvent."""
    monitor = get_dongle_monitor()
    monitor.stop()


def get_dongle_monitor() -> DongleMonitor:
    """Ambil instance singleton monitor dongle."""
    global _dongle_monitor_instance
    if _dongle_monitor_instance is None:
        _dongle_monitor_instance = DongleMonitor()
    return _dongle_monitor_instance


_dongle_monitor_instance = None
