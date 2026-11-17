# lane-r700

Lane Service untuk Impinj R700 — menerima event tag RFID via webhook,
mengambil keputusan akses secara lokal, menggerakkan relay barrier,
dan melaporkan setiap passage ke backend API.

Berjalan di **Beelink Mini S (Ubuntu)** sebagai bagian dari sistem tol OpenToll.

---

## Arsitektur

```
Impinj R700
    │  HTTP POST webhook (~100 reads/detik)
    ▼
WebhookEventSource (Flask, port 5000)
    │
    ▼
PassageTracker         ← deduplikasi reads → 1 passage per kendaraan
    │
    ▼
decide_passage()       ← keputusan lokal dari snapshot tag list
    │
    ├─ allowed → RelayDriver.open_barrier()  → barrier terbuka
    │
    └─ PassageGateway.upload()  → POST /api/v1/passages ke backend
```

---

## Komponen

| Direktori | Isi |
|---|---|
| `src/lane_r700/domain/` | Logic murni: PassageTracker, tabel keputusan |
| `src/lane_r700/application/` | Loop utama, ports (interfaces) |
| `src/lane_r700/infrastructure/` | Webhook server, relay, snapshot, spool, status reporter |
| `tests/` | Unit test domain + webhook parser |

---

## Cara Menjalankan

### Setup

```bash
cp .env.example .env
# Edit .env: isi LANE_API_KEY, R700_HOST, BEELINK_IP
pip install -e ".[dev]"
```

### Development (tanpa hardware)

```bash
# Relay dummy — tidak ada hardware yang digerakkan
RELAY_DRIVER=dummy \
LANE_API_KEY=your-lane-key \
R700_SKIP_CONFIG=true \
python -m lane_r700.main
```

### Production (Docker)

```bash
docker compose up -d
```

### Test

```bash
pytest tests/ -v
```

---

## Variabel Lingkungan

| Variabel | Default | Keterangan |
|---|---|---|
| `GATE_ID` | `gate-1` | Kode lajur gerbang |
| `LANE_API_KEY` | — **(wajib)** | Lane key dari admin panel |
| `API_BASE_URL` | `http://127.0.0.1:3001` | URL backend API |
| `R700_HOST` | — | IP Impinj R700 |
| `R700_SKIP_CONFIG` | `false` | Skip konfigurasi REST ke R700 |
| `BEELINK_IP` | `127.0.0.1` | IP Beelink di jaringan lokal |
| `WEBHOOK_PORT` | `5000` | Port HTTP server webhook |
| `RELAY_DRIVER` | `dummy` | `dummy` atau `usb_hid` |
| `RELAY_OPEN_DURATION_MS` | `500` | Durasi relay aktif (ms) |
| `IDLE_TIMEOUT_SECONDS` | `5` | Idle sebelum passage ditutup |
| `SNAPSHOT_MAX_AGE_SECONDS` | `300` | Batas usia snapshot (stale) |

Lihat `.env.example` untuk daftar lengkap.

---

## Format Webhook R700

R700 mengirim POST ke `http://<BEELINK_IP>:<WEBHOOK_PORT>/events` dengan payload:

```json
{
  "timestamp": "2026-11-17T05:05:06.374Z",
  "eventType": "tagInventory",
  "tagInventoryEvent": {
    "epcHex": "123400001999991234500049",
    "antennaPort": 1,
    "peakRssiCdbm": -6900,
    "lastSeenTime": "2026-11-17T05:05:06.327Z"
  }
}
```

Konfigurasi webhook di R700: web UI → Event Reporting → Webhook →
set URL ke `http://<BEELINK_IP>:5000/events`.

---

## Relay

| Driver | Keterangan |
|---|---|
| `dummy` | Log saja, tidak ada hardware. Default untuk dev. |
| `usb_hid` | USB HID relay module (CH340-based). Set `RELAY_USB_VENDOR_ID`, `RELAY_USB_PRODUCT_ID`. |

Untuk swap ke Modbus/PLC: tambahkan `src/lane_r700/infrastructure/relay/modbus.py`
yang mengimplementasikan interface `RelayDriver`, tanpa mengubah logika aplikasi.

---

## Bagian dari sistem OpenToll

Backend API: [slff-toll-1](https://github.com/davinalifianda123/slff-toll-1)
