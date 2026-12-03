"""HTTP API that activates the relay when the backend posts an event."""

from __future__ import annotations

import logging
import threading

from flask import Flask, Response, jsonify
from werkzeug.serving import BaseWSGIServer, make_server

from lane_r700.application.ports import RelayDriver
from lane_r700.infrastructure.relay import BarrierOpenError, RelayError

log = logging.getLogger(__name__)


class RelayEventApi:
    """Receive backend open events and pulse the configured relay."""

    def __init__(
        self,
        host: str,
        port: int,
        path: str,
        relay: RelayDriver,
        duration_ms: int,
    ) -> None:
        if not path.startswith("/"):
            raise ValueError("EVENT_API_PATH harus diawali dengan '/'")
        if duration_ms <= 0:
            raise ValueError("RELAY_OPEN_DURATION_MS harus lebih besar dari 0")
        self._host = host
        self._port = port
        self._path = path
        self._relay = relay
        self._duration_ms = duration_ms
        self._busy_lock = threading.Lock()
        self.app = self._build_app()
        self._thread: threading.Thread | None = None
        self._server: BaseWSGIServer | None = None

    def _build_app(self) -> Flask:
        app = Flask(__name__)
        logging.getLogger("werkzeug").setLevel(logging.WARNING)

        @app.get("/health")
        def health() -> Response:
            return jsonify({"status": "OK"})

        @app.post(self._path)
        def receive_event() -> Response | tuple[Response, int]:
            if not self._busy_lock.acquire(blocking=False):
                log.warning("event API: relay sedang aktif, request ditolak (409)")
                return jsonify({"status": "BUSY"}), 409
            try:
                self._relay.open_barrier(self._duration_ms)
            except BarrierOpenError:
                log.info("event API: palang masih terbuka, request ditolak (409 NOT OK)")
                return jsonify({"status": "NOT OK", "reason": "BARRIER_OPEN"}), 409
            except RelayError:
                log.exception("event API: gagal mengaktifkan relay")
                return jsonify({"status": "ERROR"}), 500
            finally:
                self._busy_lock.release()
            return jsonify({"status": "OK"})

        return app

    def start(self) -> None:
        """Start the HTTP API in a daemon thread."""
        server = make_server(
            self._host,
            self._port,
            self.app,
            threaded=True,
        )
        self._server = server
        self._thread = threading.Thread(
            target=server.serve_forever,
            daemon=True,
            name="relay-event-api",
        )
        self._thread.start()
        log.info(
            "event API berjalan di %s:%d%s",
            self._host,
            self._port,
            self._path,
        )
