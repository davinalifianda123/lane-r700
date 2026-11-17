"""Menerima event tag dari Impinj R700 melalui webhook (HTTP POST).

R700 dikonfigurasi untuk mengirim POST ke endpoint ini setiap kali tag
terbaca. Lane Service menjalankan HTTP server kecil (Flask) di thread
terpisah dan menaruh event ke queue internal.

Format payload R700 (IoT Device Interface, firmware 8.x):

    {
      "timestamp": "2026-11-17T05:05:06.374126140Z",
      "eventType": "tagInventory",
      "tagInventoryEvent": {
        "epcHex": "123400001999991234500049",
        "antennaPort": 1,
        "peakRssiCdbm": -6900,
        "frequency": 921250,
        "transmitPowerCdbm": 3000,
        "lastSeenTime": "2026-11-17T05:05:06.327632Z"
      }
    }

Hanya event dengan eventType="tagInventory" yang diproses.
EPC dikonversi dari hex mentah ("123400...") ke format "0x123400...".
"""

from __future__ import annotations

import json
import logging
import queue
import threading
from datetime import datetime, timezone

from flask import Flask, Response, request

from lane_r700.domain.passage import TagRead

log = logging.getLogger(__name__)

# Payload yang tidak bisa di-parse atau tidak punya field wajib diabaikan.
# Queue internal dibatasi agar tidak mengonsumsi RAM tak terbatas jika
# loop utama lambat.
_QUEUE_MAX = 1000


def parse_webhook_payload(raw: bytes) -> TagRead | None:
    """Parse payload HTTP POST dari R700. Kembalikan TagRead atau None.

    Tidak pernah melempar exception — payload buruk menghasilkan None.
    """
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        log.warning("webhook: payload bukan JSON valid, diabaikan")
        return None

    if not isinstance(data, dict):
        return None

    if data.get("eventType") != "tagInventory":
        # heartbeat, status, dsb — bukan baca tag
        return None

    event = data.get("tagInventoryEvent")
    if not isinstance(event, dict):
        log.warning("webhook: tagInventoryEvent tidak ada atau bukan object")
        return None

    epc_hex = event.get("epcHex")
    if not epc_hex or not isinstance(epc_hex, str):
        log.warning("webhook: epcHex tidak ada atau bukan string")
        return None

    # Validasi: hanya karakter hex
    if not all(c in "0123456789abcdefABCDEF" for c in epc_hex):
        log.warning("webhook: epcHex mengandung karakter non-hex: %.40s", epc_hex)
        return None

    # Tambahkan awalan 0x (lowercase)
    tag_id = "0x" + epc_hex.lower()

    # Gunakan lastSeenTime dari event jika ada, fallback ke timestamp envelope
    raw_time = event.get("lastSeenTime") or data.get("timestamp")
    if not raw_time:
        log.warning("webhook: tidak ada timestamp di payload")
        return None

    try:
        # Python 3.11+ bisa parse Z langsung; untuk 3.12 kita handle manual
        ts = raw_time.replace("Z", "+00:00")
        read_at = datetime.fromisoformat(ts)
    except (ValueError, AttributeError):
        log.warning("webhook: format timestamp tidak dikenal: %.40s", raw_time)
        return None

    return TagRead(tag_id=tag_id, read_at=read_at)


class WebhookEventSource:
    """HTTP server yang menerima webhook dari R700 dan mengekspos TagRead.

    Server berjalan di thread daemon sehingga tidak memblokir loop utama.
    Loop utama membaca event via `reads()`.
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 5000, path: str = "/events") -> None:
        self._host = host
        self._port = port
        self._path = path
        self._queue: queue.Queue[TagRead] = queue.Queue(maxsize=_QUEUE_MAX)
        self._app = self._build_app()
        self._thread: threading.Thread | None = None

    def _build_app(self) -> Flask:
        app = Flask(__name__)
        # Matikan log akses Flask yang berisik
        logging.getLogger("werkzeug").setLevel(logging.WARNING)

        path = self._path

        @app.post(path)
        def receive() -> Response:
            read = parse_webhook_payload(request.get_data())
            if read is not None:
                try:
                    self._queue.put_nowait(read)
                except queue.Full:
                    log.warning("webhook: queue penuh, event dibuang (tag=%s)", read.tag_id)
            # Selalu jawab 200 agar R700 tidak retry
            return Response(status=200)

        return app

    def start(self) -> None:
        """Mulai HTTP server di thread daemon."""
        self._thread = threading.Thread(
            target=self._app.run,
            kwargs={
                "host": self._host,
                "port": self._port,
                "use_reloader": False,
                "threaded": True,
            },
            daemon=True,
            name="webhook-server",
        )
        self._thread.start()
        log.info("webhook server berjalan di %s:%d%s", self._host, self._port, self._path)

    def reads(self, timeout_s: float = 0.1) -> TagRead | None:
        """Ambil satu TagRead dari queue, atau None jika timeout.

        Dipanggil oleh loop utama dalam iterasi ketat. Gunakan timeout
        pendek sehingga loop tetap bisa menjalankan expire() secara rutin.
        """
        try:
            return self._queue.get(timeout=timeout_s)
        except queue.Empty:
            return None
