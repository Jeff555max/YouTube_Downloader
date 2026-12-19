#!/bin/sh
set -eu

export DISPLAY="${DISPLAY:-:1}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/runtime-root}"
mkdir -p "$XDG_RUNTIME_DIR" "${DOWNLOAD_DIR:-/downloads}"
chmod 700 "$XDG_RUNTIME_DIR"

# Виртуальный дисплей и оконный менеджер
Xvfb "$DISPLAY" -screen 0 1280x900x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 1
openbox >/tmp/openbox.log 2>&1 &
sleep 1

# VNC слушает только localhost контейнера, снаружи доступен только noVNC (порт 6080)
x11vnc -display "$DISPLAY" -forever -shared -nopw -rfbport 5900 -localhost -quiet >/tmp/x11vnc.log 2>&1 &
websockify --web /opt/novnc 0.0.0.0:6080 127.0.0.1:5900 >/tmp/websockify.log 2>&1 &
sleep 1

echo "Video Downloader: откройте http://localhost:6080 в браузере"
exec python /app/main.py
