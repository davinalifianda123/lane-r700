"""Composition root for the backend event-to-relay service."""

from __future__ import annotations

import logging
import os
import sys
import time

from lane_r700.application.signals import should_stop, stop_on_signals
from lane_r700.infrastructure.event_api import RelayEventApi
from lane_r700.infrastructure.relay import relay_driver_factory


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger("lane_r700")
    stop_on_signals()

    host = os.environ.get("EVENT_API_HOST", "0.0.0.0")
    port = int(os.environ.get("EVENT_API_PORT", "5000"))
    path = os.environ.get("EVENT_API_PATH", "/events")
    relay_driver_name = os.environ.get("RELAY_DRIVER", "dummy")
    relay_duration_ms = int(os.environ.get("RELAY_OPEN_DURATION_MS", "500"))
    relay_config = {
        "vendor_id": os.environ.get("RELAY_USB_VENDOR_ID", "0x16c0"),
        "product_id": os.environ.get("RELAY_USB_PRODUCT_ID", "0x05df"),
        "channel": os.environ.get("RELAY_USB_CHANNEL", "1"),
    }

    relay = relay_driver_factory(relay_driver_name, relay_config)
    event_api = RelayEventApi(host, port, path, relay, relay_duration_ms)
    event_api.start()
    log.info("lane-r700 berjalan — POST event ke http://%s:%d%s", host, port, path)

    try:
        while not should_stop():
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("dihentikan oleh operator")

    log.info("lane-r700 selesai")
    return 0


if __name__ == "__main__":
    sys.exit(main())
