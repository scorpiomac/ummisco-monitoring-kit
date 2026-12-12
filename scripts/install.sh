#!/usr/bin/env bash
# Installation sur un VPS Debian/Ubuntu.
# Usage: sudo bash scripts/install.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/ummisco-monitoring}"
APP_USER="${APP_USER:-monitor}"
SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Installation UMMISCO Monitor dans ${APP_DIR}"

if ! id -u "${APP_USER}" >/dev/null 2>&1; then
  useradd --system --home "${APP_DIR}" --shell /usr/sbin/nologin "${APP_USER}"
fi

mkdir -p "${APP_DIR}"
rsync -a --exclude '.git' --exclude '.venv' --exclude 'state' --exclude 'logs' \
  --exclude 'config.yaml' --exclude '.env' \
  "${SRC_DIR}/" "${APP_DIR}/"

cd "${APP_DIR}"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

if [[ ! -f config.yaml ]]; then
  cp config.example.yaml config.yaml
  echo "!! Éditer ${APP_DIR}/config.yaml"
fi
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "!! Éditer ${APP_DIR}/.env (SMTP / SMS)"
fi

mkdir -p state logs
chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"

install -m 644 systemd/ummisco-monitor.service /etc/systemd/system/
install -m 644 systemd/ummisco-monitor.timer /etc/systemd/system/

# Adapter WorkingDirectory si APP_DIR différent
sed -i "s|/opt/ummisco-monitoring|${APP_DIR}|g" /etc/systemd/system/ummisco-monitor.service
sed -i "s|User=monitor|User=${APP_USER}|g" /etc/systemd/system/ummisco-monitor.service
sed -i "s|Group=monitor|Group=${APP_USER}|g" /etc/systemd/system/ummisco-monitor.service

systemctl daemon-reload
systemctl enable --now ummisco-monitor.timer

echo "==> Timer actif:"
systemctl list-timers ummisco-monitor.timer --no-pager
echo
echo "Tester:  sudo -u ${APP_USER} ${APP_DIR}/.venv/bin/python -m monitor --test-alert"
echo "Logs:    journalctl -u ummisco-monitor.service -f"
echo "         tail -f ${APP_DIR}/logs/monitor.log"
