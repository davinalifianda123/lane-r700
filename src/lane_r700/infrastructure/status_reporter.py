"""Mengirim laporan status Lane Service ke backend API secara periodik.

Endpoint: POST /api/v1/lane/status
Auth: header X-Lane-Key

Format laporan mengikuti laneStatusReportSchema dari packages/shared.
Metrik sistem dikumpulkan via psutil.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import httpx
import psutil

log = logging.getLogger(__name__)


class StatusReporter:
    def __init__(
        self,
        api_base_url: str,
        lane_key: str,
        gate_id: str,
        software_version: str = "0.1.0",
        timeout_s: float = 10.0,
    ) -> None:
        self._url = f"{api_base_url.rstrip('/')}/api/v1/lane/status"
        self._headers = {
            "x-lane-key": lane_key,
            "content-type": "application/json",
        }
        self._gate_id = gate_id
        self._software_version = software_version
        self._timeout = timeout_s
        # State dari komponen lain — diperbarui via setter
        self._reader_up: bool = False
        self._active_alarms: list[str] = []

    # ------------------------------------------------------------------ state

    def set_reader_up(self, up: bool) -> None:
        """Dipanggil oleh WebhookEventSource saat koneksi berubah."""
        self._reader_up = up
        if not up and "reader_down" not in self._active_alarms:
            self._active_alarms.append("reader_down")
        elif up and "reader_down" in self._active_alarms:
            self._active_alarms.remove("reader_down")

    def set_relay_error(self, error: bool) -> None:
        if error and "relay_error" not in self._active_alarms:
            self._active_alarms.append("relay_error")
        elif not error and "relay_error" in self._active_alarms:
            self._active_alarms.remove("relay_error")

    # ------------------------------------------------------------------ report

    def report(self) -> None:
        """Kumpulkan metrik dan kirim ke API. Gagal hanya di-log, tidak lempar."""
        body = self._build_body()
        try:
            resp = httpx.post(
                self._url, json=body, headers=self._headers, timeout=self._timeout,
            )
            if resp.status_code not in (200, 201, 204):
                log.warning("status report: API jawab %d", resp.status_code)
            else:
                log.debug("status report terkirim")
        except Exception as exc:
            log.warning("status report: gagal kirim: %s", exc)

    # ----------------------------------------------------------------- private

    def _build_body(self) -> dict:
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        disk_warn  = disk.percent >= 80
        disk_purge = disk.percent >= 90

        alarms = list(self._active_alarms)
        if disk_warn and "disk_filling" not in alarms:
            alarms.append("disk_filling")

        return {
            "gate_id": self._gate_id,
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "software_version": self._software_version,
            "status": {
                "alarms": alarms,
                "lane": {
                    "reader_up": self._reader_up,
                },
                "host": {
                    "cpu": {
                        "used_percent": cpu,
                        "high": cpu > 90,
                    },
                    "memory": {
                        "used_bytes": mem.used,
                        "total_bytes": mem.total,
                        "used_percent": mem.percent,
                        "high": mem.percent > 90,
                    },
                },
                "disk": {
                    "used_percent": disk.percent,
                    "warn": disk_warn,
                    "purge": disk_purge,
                    "used_bytes": disk.used,
                    "total_bytes": disk.total,
                },
            },
        }
