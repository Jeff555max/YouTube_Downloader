# syntax=docker/dockerfile:1

# Node.js 22 для yt-dlp (решение JavaScript-задач YouTube).
# Берём готовый бинарник из официального образа, чтобы не зависеть от версии Node в Debian.
FROM node:22-bookworm-slim AS node

FROM python:3.12-slim-bookworm

ARG NOVNC_VERSION=1.5.0

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:1 \
    DOWNLOAD_DIR=/downloads \
    QT_QPA_PLATFORM=xcb \
    QT_X11_NO_MITSHM=1 \
    LIBGL_ALWAYS_SOFTWARE=1

# Node.js нужен приложению для YouTube (должен быть 22+).
COPY --from=node /usr/local/bin/node /usr/local/bin/node

# FFmpeg (склейка видео+аудио, MP3), виртуальный дисплей Xvfb, VNC-сервер x11vnc,
# оконный менеджер openbox, библиотеки Qt/xcb и шрифты (кириллица + эмодзи).
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        xvfb \
        x11vnc \
        openbox \
        xauth \
        curl \
        ca-certificates \
        libstdc++6 \
        libx11-xcb1 \
        libxcb1 \
        libxcb-cursor0 \
        libxcb-icccm4 \
        libxcb-image0 \
        libxcb-keysyms1 \
        libxcb-randr0 \
        libxcb-render-util0 \
        libxcb-shape0 \
        libxcb-xfixes0 \
        libxcb-xinerama0 \
        libxcb-shm0 \
        libxcb-sync1 \
        libxcb-xkb1 \
        libxcb-glx0 \
        libxcb-util1 \
        libxcb-damage0 \
        libxkbcommon-x11-0 \
        libxrender1 \
        libxext6 \
        libxi6 \
        libxfixes3 \
        libxcomposite1 \
        libxdamage1 \
        libsm6 \
        libice6 \
        libegl1 \
        libgl1 \
        libglib2.0-0 \
        libdbus-1-3 \
        libfontconfig1 \
        libfreetype6 \
        fonts-dejavu-core \
        fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*

# noVNC — веб-клиент, через который окно приложения открывается в браузере.
RUN curl -fsSL "https://github.com/novnc/noVNC/archive/refs/tags/v${NOVNC_VERSION}.tar.gz" \
        | tar -xz -C /opt \
    && mv "/opt/noVNC-${NOVNC_VERSION}" /opt/novnc \
    && printf '%s' '<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=vnc.html?autoconnect=true&resize=scale"></head><body><a href="vnc.html?autoconnect=true&resize=scale">Open Video Downloader</a></body></html>' > /opt/novnc/index.html

WORKDIR /app

# PyQt6, yt-dlp[default] (с EJS-скриптами), pyinstaller из requirements.txt + websockify для noVNC.
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt websockify

COPY main.py downloader.py ./
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
# На случай CRLF после копирования на Windows-хост.
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh && chmod +x /usr/local/bin/entrypoint.sh

EXPOSE 6080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
