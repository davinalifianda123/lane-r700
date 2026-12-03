#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Jalankan dengan sudo: sudo bash deploy/install-autostart.sh" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${APP_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "File .env tidak ditemukan di ${APP_DIR}. Salin dari .env.example dan sesuaikan dulu." >&2
  exit 1
fi

DOCKER_BIN="$(command -v docker || true)"
if [[ -z "${DOCKER_BIN}" ]]; then
  echo "Docker tidak ditemukan di PATH." >&2
  exit 1
fi

if ! "${DOCKER_BIN}" compose version >/dev/null 2>&1; then
  echo "Plugin 'docker compose' tidak tersedia." >&2
  exit 1
fi

chmod +x "${APP_DIR}/deploy/wait-for-serial.sh" "${APP_DIR}/deploy/install-autostart.sh"

systemctl enable --now docker.service

sed \
  -e "s|__APP_DIR__|${APP_DIR}|g" \
  -e "s|__DOCKER_BIN__|${DOCKER_BIN}|g" \
  "${APP_DIR}/deploy/lane-r700.service" > /etc/systemd/system/lane-r700.service

cp "${APP_DIR}/deploy/99-lane-r700-arduino.rules" /etc/udev/rules.d/99-lane-r700-arduino.rules

udevadm control --reload-rules
udevadm trigger --subsystem-match=usb --subsystem-match=tty

systemctl daemon-reload
systemctl enable --now lane-r700.service

echo "Auto-start lane-r700 aktif."
systemctl --no-pager --full status lane-r700.service || true
