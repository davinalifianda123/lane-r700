"""Implementasi relay via Arduino Nano (USB Serial text protocol)."""

from __future__ import annotations

from collections.abc import Callable
import logging
import threading
import time
from typing import Any

from lane_r700.infrastructure.relay import BarrierOpenError, RelayError

log = logging.getLogger(__name__)


def _default_serial_factory(
    port: str,
    baudrate: int,
    timeout: float,
    write_timeout: float,
) -> Any:
    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise RelayError(
            "Library 'pyserial' tidak terinstall. Jalankan: pip install pyserial"
        ) from exc

    return serial.Serial(
        port=port,
        baudrate=baudrate,
        timeout=timeout,
        write_timeout=write_timeout,
    )


class ArduinoSerialRelay:
    """Kontrol relay via Arduino Nano dengan koneksi serial persistent.

    Protokol (ASCII line-based, diakhiri '\\n'):
      PING       -> PONG
      OPEN:<ms>  -> OK (atau ERR:<kode>)
    """

    def __init__(
        self,
        port: str = "/dev/ttyUSB0",
        baudrate: int = 115200,
        timeout_ms: int = 2000,
        boot_wait_ms: int = 2500,
        serial_factory: Callable[..., Any] | None = None,
    ) -> None:
        if not port:
            raise ValueError("RELAY_SERIAL_PORT tidak boleh kosong")
        if baudrate <= 0:
            raise ValueError("RELAY_SERIAL_BAUDRATE harus lebih besar dari 0")
        if timeout_ms <= 0:
            raise ValueError("RELAY_SERIAL_TIMEOUT_MS harus lebih besar dari 0")
        if boot_wait_ms <= 0:
            raise ValueError("boot_wait_ms harus lebih besar dari 0")

        self._port = port
        self._baudrate = baudrate
        self._timeout_s = timeout_ms / 1000.0
        self._boot_wait_s = boot_wait_ms / 1000.0
        self._serial_factory = serial_factory or _default_serial_factory
        self._serial: Any | None = None
        self._io_lock = threading.Lock()

    def close(self) -> None:
        """Tutup koneksi serial aktif jika ada."""
        with self._io_lock:
            self._reset_connection()

    def _reset_connection(self) -> None:
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None

    def _open_and_handshake(self) -> Any:
        """Buka port serial dan pastikan firmware Arduino siap menerima perintah."""
        try:
            conn = self._serial_factory(
                port=self._port,
                baudrate=self._baudrate,
                timeout=0.25,
                write_timeout=self._timeout_s,
            )
        except RelayError:
            raise
        except Exception as exc:
            raise RelayError(
                f"Tidak bisa membuka serial Arduino ({self._port}): {exc}"
            ) from exc

        try:
            deadline = time.monotonic() + self._boot_wait_s
            self._write_line(conn, "PING")
            while time.monotonic() < deadline:
                line = self._read_line(conn)
                if line == "PONG":
                    conn.timeout = self._timeout_s
                    log.info(
                        "Serial Arduino terhubung (port=%s baud=%d)",
                        self._port,
                        self._baudrate,
                    )
                    return conn
                if line == "READY":
                    # Nano baru selesai reboot via DTR; kirim PING lagi setelah siap.
                    self._write_line(conn, "PING")
                    continue
                if line == "":
                    # Kemungkinan Nano masih di bootloader; coba PING ulang sebentar lagi.
                    self._write_line(conn, "PING")
                    continue

            raise RelayError(
                f"Timeout handshake Arduino Nano di {self._port} (tidak ada respon PONG)"
            )
        except RelayError:
            try:
                conn.close()
            except Exception:
                pass
            raise
        except Exception as exc:
            try:
                conn.close()
            except Exception:
                pass
            raise RelayError(
                f"Gagal handshake serial Arduino ({self._port}): {exc}"
            ) from exc

    def _ensure_connected(self) -> Any:
        if self._serial is not None:
            return self._serial
        self._serial = self._open_and_handshake()
        return self._serial

    @staticmethod
    def _write_line(conn: Any, command: str) -> None:
        payload = f"{command}\n".encode("ascii")
        conn.write(payload)
        if hasattr(conn, "flush"):
            conn.flush()

    @staticmethod
    def _read_line(conn: Any) -> str:
        raw = conn.readline()
        if not raw:
            return ""
        if isinstance(raw, bytes):
            return raw.decode("ascii", errors="replace").strip()
        return str(raw).strip()

    def _send_open(self, duration_ms: int) -> None:
        conn = self._ensure_connected()
        try:
            if hasattr(conn, "reset_input_buffer"):
                conn.reset_input_buffer()
            conn.timeout = (duration_ms / 1000.0) + self._timeout_s
            self._write_line(conn, f"OPEN:{duration_ms}")
        except Exception as exc:
            # Koneksi lama kemungkinan terputus (USB dicabut/dicolok ulang); coba reconnect sekali.
            log.warning("Koneksi serial putus sebelum kirim OPEN, mencoba reconnect: %s", exc)
            self._reset_connection()
            conn = self._ensure_connected()
            try:
                if hasattr(conn, "reset_input_buffer"):
                    conn.reset_input_buffer()
                conn.timeout = (duration_ms / 1000.0) + self._timeout_s
                self._write_line(conn, f"OPEN:{duration_ms}")
            except Exception as retry_exc:
                self._reset_connection()
                raise RelayError(
                    f"Gagal kirim perintah OPEN ke Arduino ({self._port}): {retry_exc}"
                ) from retry_exc

        try:
            reply = self._read_line(conn)
        except Exception as exc:
            self._reset_connection()
            raise RelayError(
                f"Gagal membaca respon Arduino ({self._port}): {exc}"
            ) from exc

        if reply == "OK":
            return
        if not reply:
            self._reset_connection()
            raise RelayError(
                f"Timeout menunggu konfirmasi OK dari Arduino ({self._port})"
            )
        if reply == "ERR:BARRIER_OPEN":
            raise BarrierOpenError("Barrier ALB masih dalam keadaan terbuka")
        if reply.startswith("ERR:"):
            raise RelayError(f"Arduino menolak perintah relay: {reply}")
        self._reset_connection()
        raise RelayError(f"Respon tidak dikenal dari Arduino: {reply!r}")

    def open_barrier(self, duration_ms: int) -> None:
        """Kirim perintah OPEN:<duration_ms> dan tunggu sampai Arduino membalas OK."""
        if duration_ms <= 0:
            raise RelayError(f"Durasi relay tidak valid: {duration_ms}")

        with self._io_lock:
            log.info("RELAY OPEN (arduino_serial) — port=%s durasi=%d ms", self._port, duration_ms)
            self._send_open(duration_ms)
            log.info("RELAY CLOSE (arduino_serial) — port=%s", self._port)
