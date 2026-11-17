"""Implementasi relay palsu untuk development dan testing tanpa hardware."""

import logging
import time

log = logging.getLogger(__name__)


class DummyRelay:
    """Simulasi relay: hanya log, tidak gerakkan apapun."""

    def open_barrier(self, duration_ms: int) -> None:
        log.info("RELAY OPEN (dummy) — %d ms — barrier terbuka", duration_ms)
        time.sleep(duration_ms / 1000)
        log.info("RELAY CLOSE (dummy) — barrier tertutup")
