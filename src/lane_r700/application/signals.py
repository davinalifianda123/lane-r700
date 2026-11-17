"""Pasang signal handler agar service berhenti dengan bersih.

SIGTERM — dikirim oleh Docker / systemd saat shutdown
SIGINT  — Ctrl-C dari operator
SIGHUP  — reload (kita treat sebagai stop)

Di Windows, SIGBREAK menggantikan SIGHUP.
"""

from __future__ import annotations

import logging
import signal
import threading

log = logging.getLogger(__name__)

_stop_event = threading.Event()


def stop_on_signals() -> None:
    """Pasang handler untuk sinyal stop. Aman dipanggil dari thread utama."""

    def _handler(signum: int, _frame) -> None:  # type: ignore[type-arg]
        name = signal.Signals(signum).name
        log.info("sinyal %s diterima — memulai shutdown", name)
        _stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, _handler)

    # SIGHUP tidak ada di Windows
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, _handler)

    # SIGBREAK hanya ada di Windows
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _handler)  # type: ignore[attr-defined]


def should_stop() -> bool:
    """True jika sudah ada sinyal stop yang diterima."""
    return _stop_event.is_set()
