#!/bin/sh
set -eu
sudo apt-get update
sudo apt-get install --no-install-recommends python3-pyqt6 python3-pyqt6.qtsvg python3-pyqt6.qtwebengine qt6-wayland \
  fonts-noto-cjk python3-aiortc python3-av python3-requests python3-websocket \
  python3-dotenv python3-picamera2 python3-opencv python3-numpy python3-pil python3-tqdm \
  python3-qrcode python3-cryptography python3-gi python3-mecab mecab-ipadic-utf8 \
  alsa-utils pipewire-bin wireplumber espeak-ng python3-venv python3-dev g++
