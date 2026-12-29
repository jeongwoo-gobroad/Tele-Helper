#!/bin/sh
# Only the two fixed power commands can be used without a password.
set -eu
test "$(id -u)" -eq 0
user=${SUDO_USER:?Run with sudo from the touchscreen account}
case "$user" in ''|root|*[!a-zA-Z0-9_-]*) exit 1 ;; esac
id "$user" >/dev/null
rule=/etc/sudoers.d/tele-helper-poweroff
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
legacy="$user ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff"
printf '%s, /usr/bin/systemctl reboot\n' "$legacy" > "$tmp"
visudo -cf "$tmp"
if [ -e "$rule" ] && ! cmp -s "$tmp" "$rule"; then
    # Only upgrade the previous installer’s exact rule.
    printf '%s\n' "$legacy" | cmp -s - "$rule" || {
        echo "Custom $rule left unchanged." >&2
        exit 1
    }
fi
install -m 0440 -o root -g root "$tmp" "$rule"
visudo -c >/dev/null
