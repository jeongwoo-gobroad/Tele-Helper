#!/bin/sh
set -eu
cd "$HOME/tele"
umask 077
test -f .env
chmod 600 .env
mkdir -p "$HOME/.config/systemd/user" "$HOME/.config/autostart"
python3 fetch_model.py
sh deploy/local-tts.sh
install -m 644 deploy/tele-helper.service "$HOME/.config/systemd/user/"
install -m 644 deploy/tele-helper.desktop "$HOME/.config/autostart/"
systemctl --user daemon-reload
systemctl --user restart tele-helper.service
