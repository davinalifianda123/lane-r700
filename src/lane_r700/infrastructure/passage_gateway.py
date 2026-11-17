"""Mengirim passage ke backend API dan mengelola spool untuk retry.

Endpoint: POST /api/v1/passages
Auth: header X-Lane-Key

API menerima array passages (hingga 50 per request). Di sini kita kirim
satu per satu untuk kesederhanaan; batch bisa ditambahkan nanti.

Status dari API per passage:
  "created"   → sukses, passage baru dibuat
  "duplicate" → passage_id sudah ada, abaikan (idempoten)
  "merged"    → fallback scan sudah ada, digabung dengan data kita
  "rejected"  → data tidak valid, jangan kirim ulang
"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx

from lane_r700.domain.decision import PassageRecord
from lane_r700.infrastructure.spool import Spool

log = logging.getLogger(__name__)

_SPOOL_DRAIN_LIMIT = 5  # passage per panggilan drain()


class PassageGateway:
    def __init__(
        self,
        api_base_url: str,
        lane_key: str,
        spool: Spool,
        timeout_s: float = 10.0,
    ) -> None:
        self._url = f"{api_base_url.rstrip('/')}/api/v1/passages"
        self._headers = {
            "x-lane-key": lane_key,
            "content-type": "application/json",
        }
        self._spool = spool
        self._timeout = timeout_s

    def upload(self, record: PassageRecord) -> None:
        """Kirim satu passage ke API. Jika gagal, tambahkan ke spool."""
        payload = record.to_dict()
        try:
            self._send(payload)
        except Exception:
            log.warning(
                "upload gagal untuk passage %s — disimpan ke spool",
                record.passage_id, exc_info=True,
            )
            self._spool.add(payload)

    def drain(self) -> int:
        """Kirim ulang entri spool. Kembalikan jumlah yang berhasil."""
        return self._spool.drain(self._send, _SPOOL_DRAIN_LIMIT)

    def _send(self, payload: dict) -> None:
        """Kirim satu payload ke API. Lempar exception jika gagal."""
        body = {"passages": [payload]}
        resp = httpx.post(self._url, json=body, headers=self._headers, timeout=self._timeout)

        if resp.status_code == 401:
            raise RuntimeError(f"lane key ditolak (401) — passage_id={payload.get('passage_id')}")

        if resp.status_code not in (200, 207):
            raise RuntimeError(
                f"API jawab {resp.status_code} untuk passage {payload.get('passage_id')}: "
                f"{resp.text[:200]}"
            )

        # Parse hasil per passage
        results = resp.json().get("results", [])
        for result in results:
            status = result.get("status")
            pid = result.get("passage_id", "?")
            if status == "rejected":
                log.error(
                    "passage %s ditolak API (%s) — tidak akan dikirim ulang",
                    pid, result.get("error"),
                )
                # Tidak lempar exception — passage rejected tidak dimasukkan ke spool
                return
            if status in ("created", "merged"):
                log.debug("passage %s: %s", pid, status)
            elif status == "duplicate":
                log.debug("passage %s: duplikat (sudah ada di API)", pid)
