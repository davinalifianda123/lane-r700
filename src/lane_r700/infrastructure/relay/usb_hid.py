"""Implementasi relay via USB HID (modul relay CH340-based).

Modul relay USB HID yang umum (HW-519, dll.) menggunakan protocol HID
sederhana: kirim 8 byte ke device untuk buka/tutup relay.

Byte protocol (CH340-based, 1 channel):
  Open  channel 1: [0xA0, 0x01, 0x01, 0xA2]
  Close channel 1: [0xA0, 0x01, 0x00, 0xA1]

Jika vendor_id/product_id berbeda, sesuaikan di konfigurasi.
"""

from __future__ import annotations

import logging
import time

from lane_r700.infrastructure.relay import RelayError

log = logging.getLogger(__name__)

# Perintah buka/tutup relay per channel (1-indexed)
_CMD_OPEN  = {1: bytes([0xA0, 0x01, 0x01, 0xA2])}
_CMD_CLOSE = {1: bytes([0xA0, 0x01, 0x00, 0xA1])}


class UsbHidRelay:
    """Kontrol relay 1-channel via USB HID (CH340-based module)."""

    def __init__(self, vendor_id: int = 0x16C0, product_id: int = 0x05DF, channel: int = 1) -> None:
        self._vid = vendor_id
        self._pid = product_id
        self._channel = channel
        self._dev = None  # dibuka lazy saat pertama kali dipakai

    def _get_device(self):
        """Buka koneksi ke USB device. Lazy init, re-open jika terputus."""
        if self._dev is not None:
            return self._dev
        try:
            import hid  # type: ignore
        except (ImportError, OSError) as exc:
            raise RelayError(
                "Library 'hid' tidak terinstall. Jalankan: pip install hidapi"
            ) from exc

        try:
            dev = hid.device()
            dev.open(self._vid, self._pid)
        except Exception as exc:
            raise RelayError(
                f"Tidak bisa membuka USB relay "
                f"(vid=0x{self._vid:04X} pid=0x{self._pid:04X}): {exc}"
            ) from exc

        self._dev = dev
        log.info("USB relay terbuka (vid=0x%04X pid=0x%04X channel=%d)",
                 self._vid, self._pid, self._channel)
        return dev

    def _send(self, cmd: bytes) -> None:
        dev = self._get_device()
        try:
            # HID write: prefix dengan 0x00 (report ID)
            dev.write(b"\x00" + cmd)
        except Exception as exc:
            self._dev = None  # reset agar dicoba buka ulang
            raise RelayError(f"Gagal kirim perintah ke USB relay: {exc}") from exc

    def open_barrier(self, duration_ms: int) -> None:
        """Buka relay selama duration_ms ms, lalu tutup kembali."""
        open_cmd  = _CMD_OPEN.get(self._channel)
        close_cmd = _CMD_CLOSE.get(self._channel)
        if open_cmd is None or close_cmd is None:
            raise RelayError(f"Channel relay tidak dikenal: {self._channel}")

        log.info("RELAY OPEN — channel=%d, durasi=%d ms", self._channel, duration_ms)
        self._send(open_cmd)
        try:
            time.sleep(duration_ms / 1000)
        finally:
            self._send(close_cmd)
            log.info("RELAY CLOSE — channel=%d", self._channel)
