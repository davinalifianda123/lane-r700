# lane-r700

Service kecil yang menerima event dari backend dan mengaktifkan USB relay
untuk membuka ALB (Automatic Lane Barrier).

## Alur

```text
Backend -- POST /events --> lane-r700 --> USB relay --> ALB terbuka
Backend <-- {"status":"OK"} -----------|
```

Service menunggu pulsa relay selesai sebelum mengembalikan HTTP 200 dengan
body JSON `{"status":"OK"}`. Jika relay gagal, API mengembalikan HTTP 500
dengan body `{"status":"ERROR"}` dan detail kegagalan dicatat di log.

Batasi akses port API ke jaringan/backend tepercaya.

## Menjalankan

```bash
cp .env.example .env
# Atur RELAY_DRIVER dan konfigurasi relay di .env
pip install -e .
python -m lane_r700.main
```

Untuk development tanpa perangkat, gunakan `RELAY_DRIVER=dummy`. Untuk
production, gunakan `RELAY_DRIVER=usb_hid` dan sesuaikan USB vendor/product ID
serta channel. Jalankan dengan Docker menggunakan:

```bash
docker compose up -d
```

## API Event

- Method: `POST`
- URL default: `http://<host>:5000/events`
- Request body: tidak diperlukan; body event backend jika ada akan diabaikan.
- Sukses setelah relay selesai: HTTP 200, `{"status":"OK"}`
- Relay gagal: HTTP 500, `{"status":"ERROR"}`

## Variabel lingkungan

| Variabel | Default | Keterangan |
|---|---|---|
| `EVENT_API_HOST` | `0.0.0.0` | Alamat bind API |
| `EVENT_API_PORT` | `5000` | Port API event |
| `EVENT_API_PATH` | `/events` | Path POST untuk event pembukaan |
| `RELAY_DRIVER` | `dummy` | `dummy` atau `usb_hid` |
| `RELAY_OPEN_DURATION_MS` | `500` | Durasi relay aktif dalam ms |
| `RELAY_USB_VENDOR_ID` | `0x16c0` | USB vendor ID |
| `RELAY_USB_PRODUCT_ID` | `0x05df` | USB product ID |
| `RELAY_USB_CHANNEL` | `1` | Channel relay |
| `LOG_LEVEL` | `INFO` | Level log |
