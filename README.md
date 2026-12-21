# Tele Helper

[한국어](README.ko.md) · [Project page](https://jeongwoo-gobroad.github.io/Tele-Helper/) · [Helper sign-in](https://tele-helper.xoild.chatgpt.site/) · [3D assembly](https://tele-advisor.xoild.chatgpt.site/)

Tele Helper lets an older adult ask a family member or AI for help with a smartphone. A Raspberry Pi shows a close-up of the phone in the rear dock. The helper highlights a spot on the image. The person at the device reaches in from the side and taps their own phone. No phone-side agent or OS control permission is needed.

<img alt="Tele-Advisor Astra desktop enclosure, CAD rendering" src="docs/assets/astra.png" width="650">

## Using the device

1. The parent opens the family support tile and approves sharing on the touchscreen.
2. The helper signs in from a PC or Mac and connects. Allow microphone access for two-way voice. The published helper is for the configured family account. A new household needs its own site and credentials.
3. Click to point or choose a grid cell at 2×4, 4×8 or 8×16. Send a short note to the bottom of the parent’s display. End sharing before entering private information.
4. Home or End sharing stops the call. A new call requires another tap on the device.

The Korean touch UI also supports appointment requests via Gmail, step-by-step AI guidance, web-assisted questions with sources and charts, English or Japanese practice in eight situations at three levels, local history, font and audio settings and confirmed shutdown. Appointment times are in Korea Standard Time. Sending a request does not confirm an appointment.

[Touch guide](docs/ui.md) · [Models and Gmail](docs/services.md) · [Camera geometry](docs/hardware.md#camera-setup) · [Verification](docs/verification.md)

## Install the device server

Use 64-bit Raspberry Pi OS Trixie with a Wayland desktop, desktop auto-login and a portrait 720×1280 display. Keep existing device secrets and history in place when updating.

```sh
git clone https://github.com/jeongwoo-gobroad/Tele-Helper.git
cd Tele-Helper
mkdir -p "$HOME/tele"
cp -R server/. "$HOME/tele/"
cd "$HOME/tele"
chmod 700 .
sh deploy/dependencies.sh
test -f .env || cp .env.example .env
chmod 600 .env
sh deploy/install.sh
```

The installer downloads pinned [LibreYOLO YOLO9 Tiny](https://huggingface.co/LibreYOLO/libreyolo-web) weights, checks their SHA-256 digest and installs the desktop entry. On graphical login it starts the systemd user unit. Check with `systemctl --user status tele-helper`. The unit does not need a separate enable step.

For touchscreen shutdown, `sudo sh deploy/poweroff.sh` authorizes the current account to run the exact command `/usr/bin/systemctl poweroff` without a password. Review `/etc/sudoers.d/tele-helper-poweroff` before deploying a shared device.

The example environment starts with mock inputs and offline AI. Set `OPENAI_API_KEY`, `TELE_SITE` and `TELE_DEVICE_TOKEN` in `~/tele/.env`. Configure the [helper site](client/README.md). Set `TELE_OFFLINE=0` to enable paid AI requests. After attaching hardware, independently switch `TELE_MOCK_CAMERA` and `TELE_MOCK_AUDIO` to `0`. Restart with `systemctl --user restart tele-helper`. [Gmail setup](docs/services.md) requires the sender’s permission. Mock audio and offline mode block outgoing mail.

## Privacy and testing

Sites handles sign-in and initial WebRTC signaling. Video, audio, pointers and notes travel directly between peers. Some networks block direct connections. The device crops the camera frame locally. AI guidance uploads a gridded crop with each question or progress update. Speech, summaries, chat and optional web search can use paid OpenAI services.

The app keeps transcripts, notes, summaries and preferences in `~/tele/state/sessions.sqlite3`, without an automatic expiry date. It does not add raw audio or frames to that history. Protect access to the device account as the database is unencrypted.

```sh
cd ~/tele
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

[Device server](server/) · [Helper client](client/) · [Pages](docs/) · [Contributor guide](AGENTS.md) · [GPL-3.0](LICENSE) · [Third-party notices](docs/licenses.md)
