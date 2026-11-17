"""Composition root — kabel semua komponen dan jalankan Lane Service R700.

Semua konfigurasi dibaca dari environment variables.
Variabel yang wajib ada (tidak ada default): LANE_API_KEY.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from lane_r700.application.run_lane import run_lane
from lane_r700.application.signals import stop_on_signals
from lane_r700.domain.passage import PassageTracker
from lane_r700.infrastructure.passage_gateway import PassageGateway
from lane_r700.infrastructure.r700_config import configure_r700
from lane_r700.infrastructure.relay import relay_driver_factory
from lane_r700.infrastructure.snapshot_gateway import SnapshotGateway
from lane_r700.infrastructure.spool import Spool
from lane_r700.infrastructure.status_reporter import StatusReporter
from lane_r700.infrastructure.webhook_event_source import WebhookEventSource


def _required(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        logging.getLogger(__name__).error(
            "variabel lingkungan %s wajib diisi — service berhenti", name
        )
        sys.exit(1)
    return val


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger("lane_r700")

    stop_on_signals()

    # ------------------------------------------------------------------ config
    gate_id              = os.environ.get("GATE_ID", "gate-1")
    r700_host            = os.environ.get("R700_HOST", "")
    r700_skip_config     = os.environ.get("R700_SKIP_CONFIG", "false").lower() == "true"
    api_base_url         = os.environ.get("API_BASE_URL", "http://127.0.0.1:3001")
    lane_key             = _required("LANE_API_KEY")
    idle_timeout_s       = float(os.environ.get("IDLE_TIMEOUT_SECONDS", "5"))
    max_snapshot_age_s   = float(os.environ.get("SNAPSHOT_MAX_AGE_SECONDS", "300"))
    relay_driver_name    = os.environ.get("RELAY_DRIVER", "dummy")
    relay_duration_ms    = int(os.environ.get("RELAY_OPEN_DURATION_MS", "500"))
    webhook_host         = os.environ.get("WEBHOOK_HOST", "0.0.0.0")
    webhook_port         = int(os.environ.get("WEBHOOK_PORT", "5000"))
    webhook_path         = os.environ.get("WEBHOOK_PATH", "/events")
    status_interval_s    = float(os.environ.get("STATUS_INTERVAL_SECONDS", "30"))
    spool_path           = Path(os.environ.get("SPOOL_PATH", "var/lane-spool.jsonl"))
    snapshot_cache_path  = Path(os.environ.get("SNAPSHOT_CACHE_PATH", "var/snapshot.json.gz"))
    software_version     = os.environ.get("SOFTWARE_VERSION", "0.1.0")

    relay_config = {
        "vendor_id":  os.environ.get("RELAY_USB_VENDOR_ID", "0x16c0"),
        "product_id": os.environ.get("RELAY_USB_PRODUCT_ID", "0x05df"),
        "channel":    os.environ.get("RELAY_USB_CHANNEL", "1"),
    }

    log.info("lane-r700 v%s — gate=%s", software_version, gate_id)

    # ---------------------------------------------------------------- R700 config
    if r700_host:
        # URL webhook yang akan dikonfigurasi ke R700
        # Beelink perlu tahu IP-nya sendiri; ambil dari env atau default
        beelink_ip = os.environ.get("BEELINK_IP", "127.0.0.1")
        webhook_url = f"http://{beelink_ip}:{webhook_port}{webhook_path}"
        configure_r700(r700_host, webhook_url, skip=r700_skip_config)
    else:
        log.info("R700_HOST tidak diset — konfigurasi R700 dilewati")

    # ------------------------------------------------------------ buat komponen
    relay     = relay_driver_factory(relay_driver_name, relay_config)
    spool     = Spool(spool_path)
    snapshot  = SnapshotGateway(api_base_url, lane_key, gate_id, snapshot_cache_path)
    uploader  = PassageGateway(api_base_url, lane_key, spool)
    tracker   = PassageTracker(idle_timeout_s, new_id=lambda: str(uuid.uuid4()))
    reporter  = StatusReporter(api_base_url, lane_key, gate_id, software_version)
    source    = WebhookEventSource(webhook_host, webhook_port, webhook_path)

    if spool.pending() > 0:
        log.info("%d passage menunggu di spool dari run sebelumnya", spool.pending())

    # ---------------------------------------------------- mulai webhook server
    source.start()

    # ---------------------------------------- jalankan status reporter di thread
    def _status_loop() -> None:
        from lane_r700.application.signals import should_stop
        while not should_stop():
            reporter.report()
            time.sleep(status_interval_s)

    status_thread = threading.Thread(target=_status_loop, daemon=True, name="status-reporter")
    status_thread.start()

    # ------------------------------------------------------------ loop utama
    try:
        run_lane(
            source=source,
            relay=relay,
            snapshot_store=snapshot,
            uploader=uploader,
            tracker=tracker,
            gate_id=gate_id,
            relay_duration_ms=relay_duration_ms,
            max_snapshot_age_s=max_snapshot_age_s,
        )
    except KeyboardInterrupt:
        log.info("dihentikan oleh operator")

    log.info("lane-r700 selesai")
    return 0


if __name__ == "__main__":
    sys.exit(main())
