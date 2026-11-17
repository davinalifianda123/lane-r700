"""Mengambil dan menyimpan snapshot tag list dari backend API.

Snapshot adalah salinan lokal seluruh daftar tag yang digunakan Lane
Service untuk mengambil keputusan secara offline. API mengirimnya via
GET /api/v1/lane/snapshot?gate_id=X dengan lane key di header.

Desain:
- Snapshot disimpan ke disk (JSON) agar tersedia setelah restart.
- Saat startup, jika API tidak bisa dijangkau, muat dari disk.
- Refresh periodik: cek setiap SNAPSHOT_REFRESH_INTERVAL_S detik,
  unduh hanya jika versi lebih baru (berdasarkan field "version").
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import time
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)


class SnapshotGateway:
    def __init__(
        self,
        api_base_url: str,
        lane_key: str,
        gate_id: str,
        cache_path: Path,
        timeout_s: float = 10.0,
    ) -> None:
        self._url = f"{api_base_url.rstrip('/')}/api/v1/lane/snapshot"
        self._gate_id = gate_id
        self._headers = {"x-lane-key": lane_key}
        self._cache_path = Path(cache_path)
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._timeout = timeout_s
        self._snapshot: dict[str, Any] | None = None
        self._downloaded_at: float = -math.inf  # monotonic detik

        # Muat dari disk saat init jika ada
        self._load_from_disk()

    # ------------------------------------------------------------------ public

    def get(self) -> dict[str, Any] | None:
        """Kembalikan snapshot di memori. None jika belum ada sama sekali."""
        return self._snapshot

    def age_seconds(self) -> float:
        """Detik sejak snapshot terakhir diunduh. Infinity jika belum ada."""
        if math.isinf(self._downloaded_at) or self._downloaded_at < 0:
            return math.inf
        return time.monotonic() - self._downloaded_at

    def refresh(self) -> bool:
        """Hubungi API, unduh jika ada versi lebih baru. True = diperbarui."""
        try:
            resp = httpx.get(
                self._url,
                params={"gate_id": self._gate_id},
                headers=self._headers,
                timeout=self._timeout,
            )
        except Exception as exc:
            log.warning("snapshot: gagal hubungi API: %s", exc)
            return False

        if resp.status_code == 401:
            log.error("snapshot: lane key ditolak (401) — periksa LANE_API_KEY")
            return False
        if resp.status_code != 200:
            log.warning("snapshot: API jawab %d", resp.status_code)
            return False

        try:
            data = resp.json()
        except Exception as exc:
            log.warning("snapshot: respons bukan JSON: %s", exc)
            return False

        # Jika versi sama, tidak perlu update
        if (
            self._snapshot is not None
            and data.get("version") == self._snapshot.get("version")
        ):
            log.debug("snapshot: versi sama (%s), tidak diperbarui", data.get("version"))
            self._downloaded_at = time.monotonic()  # reset usia, data masih valid
            return False

        self._snapshot = data
        self._downloaded_at = time.monotonic()
        self._save_to_disk(data)
        log.info(
            "snapshot: diperbarui ke versi %s (%d tag)",
            data.get("version"), len(data.get("tags", [])),
        )
        return True

    # ----------------------------------------------------------------- private

    def _save_to_disk(self, data: dict) -> None:
        try:
            with gzip.open(self._cache_path, "wt", encoding="utf-8") as fh:
                json.dump(data, fh)
        except Exception as exc:
            log.warning("snapshot: gagal simpan ke disk: %s", exc)

    def _load_from_disk(self) -> None:
        if not self._cache_path.exists():
            return
        try:
            with gzip.open(self._cache_path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            self._snapshot = data
            # Usia infinity — sudah dari disk, belum dikonfirmasi API
            # Loop utama akan refresh segera
            log.info(
                "snapshot: dimuat dari disk — versi %s (%d tag) — perlu dikonfirmasi API",
                data.get("version"), len(data.get("tags", [])),
            )
        except Exception as exc:
            log.warning("snapshot: gagal muat dari disk: %s", exc)
