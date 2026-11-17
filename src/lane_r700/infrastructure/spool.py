"""Antrian lokal berbasis file untuk passage yang gagal dikirim ke API.

Disalin dan disesuaikan dari services/reader/src/reader/infrastructure/spool.py.
Lihat file asal untuk penjelasan detail tentang alasan desain ini.

Satu JSON object per baris, tertua di atas. Append adalah satu write
pendek sehingga interupsi hanya merugikan baris terakhir, dan baris yang
tidak bisa di-parse dibuang tanpa memblokir yang lain."""

import json
import logging
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

PassagePayload = dict

# ~200 byte per passage → cap mendekati 2 MB.
MAX_ENTRIES = 10_000


class Spool:
    def __init__(self, path: Path, max_entries: int = MAX_ENTRIES) -> None:
        self._path = Path(path)
        self._max = max_entries
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, payload: PassagePayload) -> None:
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, separators=(",", ":")) + "\n")
        entries = self._read()
        if len(entries) > self._max:
            dropped = len(entries) - self._max
            log.warning("spool penuh di %d entri; buang %d terlama", self._max, dropped)
            self._write(entries[dropped:])

    def pending(self) -> int:
        return len(self._read())

    def drain(self, send: Callable[[PassagePayload], None], limit: int) -> int:
        """Kirim ulang hingga `limit` entri. Kembalikan jumlah yang berhasil."""
        entries = self._read()
        if not entries:
            return 0
        done = 0
        for payload in entries[:limit]:
            try:
                send(payload)
            except Exception:
                log.warning(
                    "spool resend gagal di passage %s; %d masih menunggu",
                    payload.get("passage_id", "?"),
                    len(entries) - done,
                    exc_info=True,
                )
                break
            done += 1
        if done:
            self._write(entries[done:])
        return done

    def _read(self) -> list[PassagePayload]:
        if not self._path.exists():
            return []
        entries: list[PassagePayload] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                log.warning("membuang baris spool tidak terbaca: %.60s", line)
        return entries

    def _write(self, entries: list[PassagePayload]) -> None:
        """Ganti file secara atomik agar crash di tengah tidak merusak data."""
        fh = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self._path.parent, delete=False
        )
        try:
            with fh:
                for payload in entries:
                    fh.write(json.dumps(payload, separators=(",", ":")) + "\n")
            os.replace(fh.name, self._path)
        except BaseException:
            os.unlink(fh.name)
            raise
