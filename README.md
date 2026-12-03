# lane-r700

Service kecil yang menerima event dari backend dan memerintahkan Arduino Nano
via USB Serial untuk mengaktifkan relay pembuka ALB (Automatic Lane Barrier).

## Alur

```text
Backend -- POST /events --> lane-r700 -- USB Serial --> Arduino Nano --> Relay --> ALB terbuka
Backend <-- {"status":"OK"} -----------| <-- OK --------|
```

Service menunggu pulsa relay selesai pada Arduino Nano sebelum mengembalikan
HTTP 200 dengan body JSON `{"status":"OK"}`. Jika palang ALB terdeteksi masih
terbuka melalui sensor status di pin `D3`, Arduino tidak mengaktifkan relay dan
API mengembalikan HTTP 409 `{"status":"NOT OK","reason":"BARRIER_OPEN"}`. Jika
relay sedang aktif (request datang bersamaan), API langsung menolak dengan
HTTP 409 `{"status":"BUSY"}`. Jika komunikasi atau eksekusi relay gagal, API
mengembalikan HTTP 500 dengan body `{"status":"ERROR"}` dan detail kegagalan
dicatat di log.

Batasi akses port API ke jaringan/backend tepercaya.

## Firmware Arduino Nano

Sketch firmware tersedia di `firmware/lane_r700_relay/lane_r700_relay.ino`:

- Pin output relay: `D2` (menghindari `D13` yang berkedip saat bootloader).
- Pin sensor status ALB: `D3` (`INPUT_PULLUP`, `BARRIER_OPEN_WHEN_LOW = true` — cocok untuk `X3:NO1` & `C1-3` pada MGC Pro dengan fungsi `Open` / *Upper end position*; jika dihubungkan ke `X3:NO2` dengan fungsi `Closed`, ubah `BARRIER_OPEN_WHEN_LOW = false`).
- Polaritas default relay: `RELAY_ACTIVE_LOW = true` (set `HIGH` sebelum `pinMode(..., OUTPUT)` untuk mencegah glitch saat boot).
- Baud rate: `115200`.
- Protokol text line (`\n`):
  - `PING` → `PONG`
  - `STATUS` → `STATE:OPEN` atau `STATE:CLOSED`
  - `OPEN:<ms>` → jika sensor `D3` terbaca terbuka balas `ERR:BARRIER_OPEN`, jika tertutup aktifkan relay selama `<ms>` (maks `10000` ms), matikan, lalu balas `OK` (atau `ERR:<kode>`).

Untuk keamanan tambahan selama ~1.5 detik fase bootloader saat Nano baru dinyalakan, disarankan memasang resistor pull-up eksternal `10 kΩ` antara pin `D2` dan `5V`.

## Menjalankan

```bash
cp .env.example .env
# Atur RELAY_DRIVER dan konfigurasi serial di .env
pip install -e .
python -m lane_r700.main
```

Untuk development tanpa perangkat, gunakan `RELAY_DRIVER=dummy`. Untuk
production dengan Arduino Nano, gunakan `RELAY_DRIVER=arduino_serial` dan
sesuaikan `RELAY_SERIAL_PORT`.

### Docker Compose (Mini PC Linux)

1. Flash `firmware/lane_r700_relay/lane_r700_relay.ino` ke Arduino Nano.
2. Cek path device yang stabil di host Linux:
   ```bash
   ls -l /dev/serial/by-id/
   ```
3. Aktifkan `devices:` pada `docker-compose.yml` dan arahkan `RELAY_SERIAL_DEVICE` di `.env` ke device host (mis. `/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0`), lalu jalankan:
   ```bash
   docker compose up -d --build
   ```

### Auto-Start Saat Mini PC Nyala (24/7 Headless)

Agar `lane-r700` otomatis berjalan saat Beelink dinyalakan tanpa perlu login desktop atau membuka VS Code:

1. Pastikan `.env` sudah diset (`RELAY_DRIVER=arduino_serial` dan `RELAY_SERIAL_DEVICE`).
2. Jalankan installer `systemd` + `udev` satu kali di Beelink:
   ```bash
   sudo bash deploy/install-autostart.sh
   ```
   Installer ini akan:
   - Mengaktifkan `docker.service` dan `lane-r700.service` saat boot.
   - Menunggu device USB serial siap sebelum `docker compose up -d --force-recreate`.
   - Memasang aturan `udev` ([99-lane-r700-arduino.rules](deploy/99-lane-r700-arduino.rules)) untuk menonaktifkan *USB autosuspend* pada Arduino Nano dan me-restart service otomatis jika kabel USB tercabut-colok.
3. Aktifkan **Restore on AC Power Loss → Power On** di BIOS Beelink agar Mini PC otomatis menyala sendiri setelah listrik padam.
4. Cek status kapan saja dengan:
   ```bash
   sudo systemctl status lane-r700
   docker compose ps
   ```

## API Event

- Method & URL:
  - `POST http://<host>:5000/events` — memicu buka barrier
  - `GET http://<host>:5000/health` — liveness check (`HTTP 200`, `{"status":"OK"}`)
- Request body: tidak diperlukan; body event backend jika ada akan diabaikan.
- Sukses setelah relay selesai: HTTP 200, `{"status":"OK"}`
- Palang masih terbuka (sensor `D3` aktif): HTTP 409, `{"status":"NOT OK","reason":"BARRIER_OPEN"}`
- Relay sedang aktif (request paralel): HTTP 409, `{"status":"BUSY"}`
- Relay gagal: HTTP 500, `{"status":"ERROR"}`

## Variabel lingkungan

| Variabel | Default | Keterangan |
|---|---|---|
| `EVENT_API_HOST` | `0.0.0.0` | Alamat bind API |
| `EVENT_API_PORT` | `5000` | Port API event |
| `EVENT_API_PATH` | `/events` | Path POST untuk event pembukaan |
| `RELAY_DRIVER` | `dummy` | `dummy` atau `arduino_serial` |
| `RELAY_OPEN_DURATION_MS` | `500` | Durasi relay aktif dalam ms |
| `RELAY_SERIAL_PORT` | `/dev/ttyUSB0` | Port serial Arduino Nano di container/host |
| `RELAY_SERIAL_BAUDRATE` | `115200` | Baud rate serial Arduino Nano |
| `RELAY_SERIAL_TIMEOUT_MS` | `2000` | Margin timeout respon serial dalam ms |
| `RELAY_SERIAL_BOOT_WAIT_MS` | `2500` | Waktu tunggu boot/handshake awal (DTR reset) |
| `LOG_LEVEL` | `INFO` | Level log |
