#!/bin/sh
# Only the exact power-off command can be used without a password.
set -eu
test "$(id -u)" -eq 0
user=${SUDO_USER:?Run with sudo from the touchscreen account}
case "$user" in ''|root|*[!a-zA-Z0-9_-]*) exit 1 ;; esac
id "$user" >/dev/null
rule=/etc/sudoers.d/tele-helper-poweroff
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf '%s ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff\n' "$user" > "$tmp"
visudo -cf "$tmp"
if [ -e "$rule" ]; then cmp "$tmp" "$rule"; else install -m 0440 -o root -g root "$tmp" "$rule"; fi
visudo -c >/dev/null
