#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${1:-.env}"
MAX_WAIT_SECONDS="${2:-30}"

read_env_value() {
  local key="$1"
  local file="$2"
  if [[ ! -f "$file" ]]; then
    return 0
  fi
  local line
  line="$(grep -E "^${key}=" "$file" | tail -n 1 || true)"
  if [[ -z "$line" ]]; then
    return 0
  fi
  local val="${line#*=}"
  val="${val%\"}"
  val="${val#\"}"
  val="${val%\'}"
  val="${val#\'}"
  printf '%s' "$val"
}

RELAY_DRIVER="$(read_env_value "RELAY_DRIVER" "$ENV_FILE")"
if [[ "$RELAY_DRIVER" == "dummy" ]]; then
  exit 0
fi

SERIAL_DEVICE="$(read_env_value "RELAY_SERIAL_DEVICE" "$ENV_FILE")"
if [[ -z "$SERIAL_DEVICE" ]]; then
  SERIAL_DEVICE="$(read_env_value "RELAY_SERIAL_PORT" "$ENV_FILE")"
fi
if [[ -z "$SERIAL_DEVICE" ]]; then
  SERIAL_DEVICE="/dev/ttyUSB0"
fi

elapsed=0
while [[ ! -e "$SERIAL_DEVICE" ]]; do
  if (( elapsed >= MAX_WAIT_SECONDS )); then
    echo "Timeout menunggu device serial: $SERIAL_DEVICE" >&2
    exit 1
  fi
  sleep 1
  ((elapsed += 1))
done
