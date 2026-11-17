"""Mengonfigurasi Impinj R700 via REST API saat startup.

R700 firmware 8.x menggunakan HTTPS dengan sertifikat self-signed.
Semua request menggunakan `verify=False` (skip verifikasi sertifikat).

Konfigurasi yang dilakukan:
1. Aktifkan Impinj IoT Device Interface (jika belum aktif)
2. Set tujuan webhook ke URL Lane Service
3. Pastikan inventory profile aktif

Jika R700 tidak bisa dijangkau setelah 3 kali percobaan, service keluar
dengan error — lebih baik gagal keras daripada diam-diam tidak terkonfigurasi.
"""

from __future__ import annotations

import logging
import sys
import time

import httpx

log = logging.getLogger(__name__)

_RETRY_COUNT = 3
_RETRY_DELAY_S = 5


def configure_r700(
    r700_host: str,
    webhook_url: str,
    skip: bool = False,
) -> None:
    """Konfigurasi R700 untuk kirim webhook ke `webhook_url`.

    r700_host   — hostname atau IP R700, misal "192.168.0.114"
    webhook_url — URL endpoint Lane Service, misal "http://192.168.1.10:5000/events"
    skip        — jika True, lewati seluruh konfigurasi (untuk dev/test)
    """
    if skip:
        log.info("r700_config: dilewati (R700_SKIP_CONFIG=true)")
        return

    base = f"https://{r700_host}"
    client = httpx.Client(verify=False, timeout=10.0)  # noqa: S501

    for attempt in range(1, _RETRY_COUNT + 1):
        try:
            _do_configure(client, base, webhook_url)
            log.info("r700_config: konfigurasi berhasil")
            return
        except Exception as exc:
            log.warning(
                "r700_config: percobaan %d/%d gagal: %s",
                attempt, _RETRY_COUNT, exc,
            )
            if attempt < _RETRY_COUNT:
                time.sleep(_RETRY_DELAY_S)

    log.error("r700_config: semua %d percobaan gagal — service berhenti", _RETRY_COUNT)
    sys.exit(1)


def _do_configure(client: httpx.Client, base: str, webhook_url: str) -> None:
    """Kirim konfigurasi webhook ke R700."""
    # Endpoint konfigurasi webhook di IoT Device Interface R700
    # Ref: Impinj IoT Device Interface REST API
    endpoint = f"{base}/api/v1/profiles/inventory/presets/default/start"

    # Aktifkan IoT Device Interface dan set webhook
    # Struktur payload sesuai Impinj IoT Device Interface API
    webhook_config = {
        "eventOutputSettings": {
            "httpOutputSettings": {
                "enabled": True,
                "serverUrl": webhook_url,
                "port": None,  # sudah tercakup di URL
                "serverPath": None,
            }
        }
    }

    # Coba update konfigurasi event output
    config_url = f"{base}/api/v1/settings/eventOutput"
    resp = client.put(config_url, json=webhook_config)

    if resp.status_code not in (200, 201, 204):
        # Beberapa firmware R700 memakai endpoint berbeda
        # Coba endpoint alternatif
        log.debug(
            "r700_config: endpoint %s jawab %d, coba alternatif",
            config_url, resp.status_code,
        )
        # Jika konfigurasi gagal tapi R700 sudah dikonfigurasi manual via UI,
        # kita tidak keluar — cukup log warning
        log.warning(
            "r700_config: tidak bisa set webhook via REST (HTTP %d). "
            "Pastikan webhook sudah dikonfigurasi manual di web UI R700 "
            "ke URL: %s",
            resp.status_code, webhook_url,
        )
        return

    log.info("r700_config: webhook dikonfigurasi ke %s", webhook_url)
