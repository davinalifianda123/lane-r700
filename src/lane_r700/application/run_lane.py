"""Loop utama Lane Service R700.

Alur per iterasi:
  1. expire() — tutup passage yang sudah idle
  2. reads()  — ambil TagRead dari webhook (non-blocking, timeout pendek)
  3. Jika TagRead: observe() → jika passage baru: decide → relay → upload
  4. Drain spool periodik
  5. Refresh snapshot periodik

Satu baris log per passage:
  OPEN|DENY tag=0x... reason=... gate=... passage=...
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from lane_r700.application.ports import PassageUploader, RelayDriver, SnapshotStore
from lane_r700.application.signals import should_stop
from lane_r700.domain.decision import PassageDecision, PassageRecord, decide_passage
from lane_r700.domain.passage import Passage, PassageTracker, TagRead
from lane_r700.infrastructure.webhook_event_source import WebhookEventSource

log = logging.getLogger(__name__)

# Interval drain spool: pendek saat API baru dijangkau, panjang setelah gagal
_BUSY_DRAIN_INTERVAL_S = 2.0
_FAILED_DRAIN_INTERVAL_S = 30.0
_SNAPSHOT_REFRESH_INTERVAL_S = 30.0


def run_lane(
    source: WebhookEventSource,
    relay: RelayDriver,
    snapshot_store: SnapshotStore,
    uploader: PassageUploader,
    tracker: PassageTracker,
    gate_id: str,
    relay_duration_ms: int,
    max_snapshot_age_s: float,
    on_decision: Callable[[Passage, PassageDecision], None] | None = None,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Jalankan loop utama hingga sinyal stop diterima."""

    last_drain = monotonic()
    last_snapshot_refresh = monotonic()
    drain_interval = _BUSY_DRAIN_INTERVAL_S

    # Refresh snapshot segera saat startup
    _try_refresh_snapshot(snapshot_store)
    last_snapshot_refresh = monotonic()

    log.info("lane %s mulai berjalan — menunggu event RFID...", gate_id)

    while not should_stop():
        now = monotonic()

        # --- Expire passage idle ---
        expired = tracker.expire(now)
        if expired:
            log.debug("passage berakhir untuk tag: %s", expired)

        # --- Ambil satu event dari webhook ---
        read = source.reads(timeout_s=0.1)

        if read is not None:
            passage = tracker.observe(read, now)
            if passage is not None:
                _handle_new_passage(
                    passage=passage,
                    relay=relay,
                    snapshot_store=snapshot_store,
                    uploader=uploader,
                    gate_id=gate_id,
                    relay_duration_ms=relay_duration_ms,
                    max_snapshot_age_s=max_snapshot_age_s,
                    on_decision=on_decision,
                )

        # --- Drain spool periodik ---
        if now - last_drain >= drain_interval:
            sent = uploader.drain()
            if sent > 0:
                log.info("spool: %d passage terkirim ulang", sent)
                drain_interval = _BUSY_DRAIN_INTERVAL_S
            else:
                drain_interval = _FAILED_DRAIN_INTERVAL_S
            last_drain = monotonic()

        # --- Refresh snapshot periodik ---
        if now - last_snapshot_refresh >= _SNAPSHOT_REFRESH_INTERVAL_S:
            _try_refresh_snapshot(snapshot_store)
            last_snapshot_refresh = monotonic()

    log.info("lane %s berhenti", gate_id)


def _handle_new_passage(
    passage: Passage,
    relay: RelayDriver,
    snapshot_store: SnapshotStore,
    uploader: PassageUploader,
    gate_id: str,
    relay_duration_ms: int,
    max_snapshot_age_s: float,
    on_decision: Callable[[Passage, PassageDecision], None] | None,
) -> None:
    """Proses satu passage baru: putuskan, gerakkan relay, upload."""

    snapshot = snapshot_store.get()
    age_s = snapshot_store.age_seconds()

    decision = decide_passage(
        snapshot=snapshot,
        tag_id=passage.tag_id,
        snapshot_age_s=age_s,
        max_age_s=max_snapshot_age_s,
    )

    # Log satu baris per passage
    action = "OPEN" if decision.allowed else "DENY"
    log.info(
        "%s tag=%s reason=%s gate=%s passage=%s",
        action, passage.tag_id, decision.reason, gate_id, passage.passage_id,
    )

    if on_decision is not None:
        on_decision(passage, decision)

    # Gerakkan relay jika diizinkan
    if decision.allowed:
        try:
            relay.open_barrier(relay_duration_ms)
        except Exception as exc:
            log.error("relay gagal untuk passage %s: %s", passage.passage_id, exc)

    # Susun record dan upload
    decided_at = datetime.now(timezone.utc).isoformat()
    record = PassageRecord(
        passage_id=passage.passage_id,
        tag_id=passage.tag_id,
        gate_id=gate_id,
        read_at=passage.started_at.isoformat(),
        decided_at=decided_at,
        allowed=decision.allowed,
        reason=decision.reason,
        enforce_reason=None,     # tidak ada plate check
        mode="off",              # tidak ada plate check
        snapshot_version=decision.snapshot_version,
        stale_list=decision.stale_list,
        plate_expected=decision.plate_expected,
        vehicle_description=decision.vehicle_description,
    )
    uploader.upload(record)


def _try_refresh_snapshot(snapshot_store: SnapshotStore) -> None:
    try:
        updated = snapshot_store.refresh()
        if updated:
            log.info("snapshot diperbarui")
    except Exception as exc:
        log.warning("refresh snapshot gagal: %s", exc)
