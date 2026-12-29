# Tele Helper 1.5.2

[한국어](README.ko.md) · [Project page](https://jeongwoo-gobroad.github.io/Tele-Helper/) · [Helper sign-in](https://tele-helper.xoild.chatgpt.site/) · [3D assembly](https://tele-advisor.xoild.chatgpt.site/)

Tele Helper lets an older adult ask a family member or AI for help with a smartphone. A Raspberry Pi shows a close-up of the phone in the rear dock. The helper highlights a spot on the image. The person at the device reaches in from the side and taps their own phone. No phone-side agent or OS control permission is needed.

<img alt="Tele-Advisor Astra desktop enclosure, CAD rendering" src="docs/assets/astra.png" width="650">

## Power options in 1.5.2

On the device, tap **전원 (Power)**. Choose **완전히 꺼짐 (Power off)** to leave the Raspberry Pi off or **재부팅 (Restart)** to turn it back on automatically. Confirm with **전원 끄기** or **지금 재부팅**. Back returns to the choices and Cancel returns home. Neither action affects the phone.

## Drag to read in 1.5.1

Drag any message down for earlier turns or up for later ones. At the bottom, streaming replies scroll as they grow. Scroll up to pause and return to the bottom to resume.

In AI phone guidance, choose a progress message and tap **보내기** (Send). Only Send captures the current still frame for the original and grid JPEGs. **선택 취소** cancels without capturing or requesting guidance. Chat and language practice do not send camera images.

## Two family support modes in 1.5.0

Open the family support tile and choose a voice call on the Pi. End the call before switching modes.

- **기기 관리 (Device)** starts with audio. The web helper requests control with **기기 조작 요청**. After **이번 통화만 허용** on the Pi, the helper can navigate the app, change permitted settings and read conversation and support history. Only opening Camera settings shows a camera preview, which may expose more surroundings. Passwords, power off, restart, debugging and sending bookings are unavailable remotely.
- **조작 중지** revokes app access while the call continues. Home inside the shared view returns to its menu. Use **공유 끝내기** at the top to end the call.
- **폰 관리 (Phone)** shares camera video for pointers, boxes and notes. The person holding the phone taps it.
- **설정 → 카메라** previews the four crop margins and rotation before saving. The default keeps the whole frame with zero additional rotation. See [camera settings](docs/hardware.md#카메라-화면과-ai에-보내는-사진).

## Camera and maps

The view stays at the same scale and angle when a hand covers the phone. The Pi, the [web helper](client/README.md) and the two images sent to AI all use the saved camera view. **Cover private details on the phone and clear the area around it before sharing or asking for help.**

In AI chat, ask “Where is the museum we talked about?” The app searches the web and opens a single match in KakaoMap. If several places fit, tap one of up to five names or say “the second one.” Check the branch and district on the map. The Pi uses a separate [Qt WebEngine browser](docs/services.md#지도와-웹-출처-열기) without a desktop browser sign-in or a Kakao API key.

## Call audio in 1.3.1

Use the [web helper](client/README.md) to select your microphone and, in supported browsers, your speaker. The browser remembers explicit choices. Check **송신** as you speak and **수신** as the other person replies. **부모님 기기에 소리 도착** means the Pi wrote non-silent audio to its output stream. Ask the listener to confirm they can hear it. Select **소리 다시 연결** to reconnect audio without losing the video or notes. If the Pi headset is unplugged, reconnect it and start a new call.

## What’s new in 1.3.0

- In 1.3.0, the Pi enlarged and leveled a detected phone. Version 1.4.0 keeps the [full camera view](docs/hardware.md#camera-setup) throughout the session.
- **Two-way voice.** The [helper](client/README.md) can select a microphone or retry access during a call. The Pi waits for its [USB headset](docs/hardware.md#usb-이어폰과-마이크) to start and keeps the same input and output for that call.
- **Current information.** AI chat automatically searches for weather, exchange rates and market prices even with **웹 참고** unchecked. Set an optional city or district on the Pi with `TELE_DEFAULT_REGION`.

## Wi-Fi update · 23 December 2026

Available on `main` after the 1.2.0 release. Preview the [Wi-Fi settings](https://jeongwoo-gobroad.github.io/Tele-Helper/?lang=en&screen=wifi#tour) and [touch keyboard](https://jeongwoo-gobroad.github.io/Tele-Helper/?lang=en&screen=wifi-keyboard#tour).

- Check the signal in the top bar and join a network on the touchscreen. The app encrypts an entered password after a successful connection and looks for the last selected protected network at startup.
- During a brief interruption, the helper hides the picture and waits up to 10 seconds. If the call ends, the parent approves sharing again. A dropped SSH session requires a fresh ticket.
- In [Pi 5 tests](docs/verification.md#와이파이와-외부망-연결), restarting the app rejoined a saved hotspot in 9.0 seconds with Wi-Fi disconnected and 11.1 seconds when switching from another network. Each condition was measured once. A call with simulated audio and video and a separate SSH login succeeded across two different public IP addresses.

## What’s new in 1.2.0

- **On-device speech** is now the default. On a Raspberry Pi 5, loading Korean, Japanese and US English voices at startup cut [first-sentence synthesis time](docs/verification.md#앱-시작-시-음성-모델-준비) by 0.83–0.90 seconds across three test sentences. Speech recognition and AI replies can still incur API charges.
- **Phone guidance** compares the original phone image with a gridded copy and marks a cell or intersection. When confidence is low, it [checks the web](docs/services.md#휴대전화-지원의-조건부-검색) before showing the answer.
- **Language practice** offers guided situations and [free conversation](docs/ui.md#영어와-일본어-연습하기). Japanese text shows readings above kanji, and learners can finish a conversation with feedback in Korean.
- **The family helper’s name** comes from [`TELE_HELPER_NAME`](docs/services.md#가족-이름-설정) on the Pi. Public examples use 가족 (family).

## Using the device

Enable **설정 → 디버깅** (Settings → Debugging) for simulated camera and audio during SSH maintenance. Clear the checkbox to use the camera and real audio. The choice takes effect immediately and survives restarts. Owner SSH remains separate in both modes.

With Debugging off, look for the headset icon beside Wi-Fi. A **green headset** means both the earpiece and microphone were detected. A **red headset with a slash** means one or both are missing. Settings shows each [USB headset](docs/hardware.md#usb-이어폰과-마이크) connection separately. Debugging hides the icon.

Tap the headset on any page to adjust the device and app together from 0 to 100%. Tap **완료** (Done) to keep reading or continue a call. The AI voice level remains a separate relative setting. With Camera Module 3, the Pi uses the full sensor width and continuous close focus when available. [Hardware checks](docs/verification.md#실물-헤드셋과-카메라) cover real USB input, silent playback and an actual phone in the dock.

Check the Wi-Fi signal in the top bar. To switch networks, open **설정 → 와이파이** (Settings → Wi-Fi), select a network, then tap **연결하기** (Connect). A [touch keyboard](docs/ui.md#와이파이-연결하기) appears when a password is needed. End any screen sharing before entering a password. The signal shows the Pi’s link to the router. An internet connection is still needed for online services.

At startup the app looks for the last protected network you connected to in Settings. If the name and security type match, it prefers that network even if the Pi is on another Wi-Fi network. If it is out of range, the current connection stays in place. Tap **앱 시작 때 연결** to remember an already connected protected network. **자동 연결 해제** clears the app’s saved choice and any password it stored. NetworkManager keeps its own saved networks and may still reconnect. The app never chooses an open network for automatic connection.

1. Connect the headset, check the entire camera view for private items, then open the family support tile and tap **폰 관리** on the touchscreen.
2. The helper signs in from a PC or Mac and connects. Allow microphone access for two-way voice. If audio is blocked, check browser permissions. Use the microphone button to retry input or **소리 켜기** to resume playback. If the Pi loses a USB endpoint, reconnect the headset and start a new call. The published helper is for the configured family account. A new household needs its own site and credentials.
3. Point or highlight a cell. The grid covers the selected camera image, excluding the outer margins. Image detail determines whether to use 2, 4 or 8 columns. The row count keeps each cell close to square. The helper can override the column count. If someone moves the phone, mark the new position. Send a short note to the bottom of the parent’s display. End sharing before entering private information.
4. Home or End sharing stops the call. A new call requires another tap on the device.

The Korean touch UI also supports appointment requests via Gmail, step-by-step AI guidance, web-assisted questions with sources and charts, English and Japanese free conversation and eight study situations at three levels, local history, font and audio settings and confirmation before powering off or restarting. AI replies start with animated dots and appear progressively in one bubble. Speech uses the completed answer. Lessons show a flag, language and either the situation or 프리토킹 (free conversation). Choose light, dark or automatic colors based on locally calculated sunrise and sunset. Idle dimming defaults to five minutes. Select 1–120 minutes or zero to disable it. The first tap restores brightness. Appointment times are in Korea Standard Time. Sending a request does not confirm an appointment.

[Touch guide](docs/ui.md) · [Models and Gmail](docs/services.md) · [Camera geometry](docs/hardware.md#camera-setup) · [Verification](docs/verification.md)

## Web references and voice

Text appears as it arrives. Once the answer is final, **음성으로 합성 중…** appears in its bubble and on the associated map while the Pi prepares speech. The indicator clears when playback starts, fails or is cancelled.

**AI한테 지원받기** uses the latest saved field of view to answer a question or check progress. GPT-6 Luna first replies without web tools and estimates its confidence. Below 0.97, the app withholds the draft and checks the same two images once more with a required web search. Only a completed search with a usable HTTPS source can replace that draft. [The screen tests](docs/benchmarks/README.md) show that a confident answer can still point to the wrong place. Compare the label with the instruction before tapping.

AI guidance can shade a grid cell with a border or draw a translucent circle centered on a grid intersection. The AI selects a color and opacity for the mark. Check the label or icon under the mark before tapping the actual phone. When no tap is needed, the AI can answer without a mark. During a family call, the helper controls the pointer and grid manually. [How AI marks work](docs/services.md#ai-지원의-위치-표시)

GPT‑6 Luna uses medium reasoning for phone guidance and low reasoning for chat, language practice and reviews. An automatic lesson opener without web search uses `none`. [See the effort comparison](docs/benchmarks/effort.md). Select **깊은 사고** in any of these modes to use GPT‑6.2 Sol at high effort. This can take longer and cost more. Two consecutive **잘 안돼요** submissions on one step prompt the user to opt in for the next request. Accepting does not resend the previous question. The threshold is adjustable from one to ten. Set it to zero to turn off suggestions.

In AI chat, check **웹 참고** beside the microphone to require a search with sources. Even when unchecked, the app requests a search for time-sensitive questions such as tomorrow’s weather, current exchange rates and shopping comparisons. The model can also search when needed for other questions. Shopping comparisons include quantities, shipping and membership conditions when available. Prices appear after the product source check. Verify any final price on the merchant’s page.

For local questions, the place you name takes priority. A follow-up can use the place named earlier. If neither supplies a location, the app can use `TELE_DEFAULT_REGION` from the Pi’s private `~/tele/.env`. Enter only a city or district because the name can be sent to the AI and used in web searches. Restart the app after editing the file. The separate sunrise and sunset settings use `TELE_LATITUDE` and `TELE_LONGITUDE`.

Chat replies show Markdown headings, emphasis, lists, quotes and code as they arrive and when you reopen them in history. Speech reads the finished reply without the formatting symbols. For [long conversations](docs/ui.md#긴-대화-읽기), hold the bar on the right for about half a second, then drag the wider blue handle up or down. While you read earlier messages, incoming text leaves your position unchanged.

For English or Japanese, **학습** offers eight situations with a Korean meaning below each phrase. In **실제 회화**, pick a language and difficulty, then talk about anything. The AI follows your lead in that language. The Pi shows hiragana above Japanese kanji using the local MeCab and IPADIC packages installed by `deploy/dependencies.sh`. Stored text and speech use the original wording. Both modes search only when you check **웹 참고**. After at least one exchange, tap **회화 끝내고 한국어 리뷰 보기** to finish the conversation, hear feedback in Korean and try a new phrase with its translation. The [review](docs/services.md#외국어-학습과-실제-회화) uses the transcript, so it cannot assess pronunciation.

Check each source’s domain. The upper button, **QR코드 표시하기**, shows a code to scan with your phone. The lower button, **웹에서 바로보기**, opens a public HTTPS page on the Pi. If a page won’t open in the app, try the QR code. During guidance, **QR코드 접기** or Back returns to the same step. Local history retains sources, marks, charts, place choices and completed conversation reviews.

In **설정 → AI 목소리 설정**, switching to **기기에서 읽기** (on device) loads the model and voices in the background. Choose a row and preview Korean, Japanese or US English. **OpenAI로 읽기** offers six voices and sends the text to OpenAI for potentially billable synthesis. The app remembers the voice for each engine separately. Both use the same reading speed (70–130%) and AI volume (0–100%). Local failures never trigger a paid fallback. Speech recognition and AI answers still follow the online settings.

## Owner maintenance

An optional [SSH connector](client/maintenance/README.md) can run independently of a call when the Pi is online. Pair a trusted PC or Mac and pin the Pi host key once. After signing in, choose SSH and request a single-use tunnel password. Run the displayed command on the paired computer, then authenticate to the existing OpenSSH account. The separate service does not start screen sharing. No router port forwarding is needed.

After a Wi-Fi or IP change, each new connection discovers the current addresses. An active call or SSH session can drop. If a call ends, the parent approves sharing again and the helper starts a new call. For SSH, request a new tunnel password and use the updated command. On restrictive networks, see [TURN and connection options](client/README.md).

## Install the device server

Use 64-bit Raspberry Pi OS Trixie with a Wayland desktop, desktop auto-login and a portrait 720×1280 display. Keep existing device secrets and history in place when updating.

Replace `REPOSITORY_URL` in the first command with the URL from **Code → HTTPS** in this repository.

```sh
git clone REPOSITORY_URL Tele-Helper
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

Set `TELE_HELPER_NAME=가족` in the Pi’s private `~/tele/.env`. Replace the value with a short name (1–6 Korean or Latin letters, including internal spaces). Run `systemctl --user restart tele-helper`. The Pi uses this name in family support, booking emails and history. Missing or invalid names default to 가족 (family). Public screenshots always use 가족. Login and SSH accounts stay separate.

The installer adds a desktop entry. On graphical login it starts the systemd user unit. Check with `systemctl --user status tele-helper`. The unit does not need a separate enable step.

For an inverted camera mount, change `TELE_ROTATION` from the default `90` to `270` in the device's `.env`. Restart the app with `systemctl --user restart tele-helper`.

Place the phone upright with all four corners inside the camera view. The app preserves the chosen view without automatically zooming or straightening it. Installation and everyday use require no detection or leveling weights.

For [Wi-Fi setup](docs/hardware.md#와이파이-설치-점검), use NetworkManager and `python3-gi` with an active desktop account allowed to scan and change networks. The app can reuse a saved NetworkManager profile without reading its password. When you type a new password and connect successfully, the app encrypts its copy in `~/tele/state/` and keeps the key separately in `~/.config/tele-helper/`. Protect both directories and the Pi account. Keep credentials out of `.env`, support history and public backups.

The same scripts install [Kitten TTS 2 Mini](https://huggingface.co/KittenML/kitten-tts-2-mini) in a separate Python environment, verify the model and voices by SHA-256 and synthesize three test phrases. Run both installation scripts after upgrading an existing device. See the [license notes](docs/licenses.md#기기-내-음성-합성). With mock audio and `TELE_LOCAL_AUDIO_TEST=1`, local synthesis runs in memory without speaker playback. To save public samples in a new private directory, run `.venv-tts/bin/python -m checks.local_tts --full --save ~/tele-qa/voice-samples` from `~/tele`.

Run `sudo sh deploy/poweroff.sh` on installation or upgrade to 1.5.2. It grants the current account passwordless access to the exact commands `/usr/bin/systemctl poweroff` and `/usr/bin/systemctl reboot`. It upgrades the original rule but stops if it finds a custom `/etc/sudoers.d/tele-helper-poweroff`. Both actions require `TELE_ALLOW_SHUTDOWN=1` in the app service.

The example environment starts with mock inputs and offline AI. Set `OPENAI_API_KEY`, `TELE_SITE` and `TELE_DEVICE_TOKEN` in `~/tele/.env`. Configure the [helper site](client/README.md). Set `TELE_OFFLINE=0` to enable paid AI requests and restart with `systemctl --user restart tele-helper`. Then clear Debugging in Settings. This saved choice takes precedence over the initial `TELE_MOCK_CAMERA` and `TELE_MOCK_AUDIO` flags. Offline mode keeps simulation on. Use `TELE_AUDIO_DEVICE=usb` for a digital USB headset with PipeWire or `default` for the existing ALSA route. [Gmail setup](docs/services.md) requires the sender’s permission. Mock audio and offline mode block outgoing mail.

## Privacy and testing

The [daily usage check](docs/benchmarks/day.md) exercises an hour of English and Japanese practice and five spoken questions. It runs offline by default. Only `--live` runs at real-time pace and uses paid transcription, replies, search and summaries. Compare the receipts against two project cost exports locally. Keep the exports private.

Sites handles sign-in and initial WebRTC signaling. Peers normally exchange video, audio, pointers and notes directly. When direct connections fail, the helper can load a trusted, short-lived TURN configuration in the browser for an encrypted relay call. The relay can see connection metadata. Its credentials stay out of Sites and the device. See [connection options](client/README.md).

**Before sharing or sending a guidance request, cover passwords, verification codes, payment details and private notifications. Remove private items around the phone as well.** The chosen view is visible during Phone calls. For each online guidance question or progress update, the Pi sends OpenAI the conversation text and two JPEGs from the same frame. Both show the same selected area. One retains the original detail for reading text and icons. The other has a grid for locating the target. The model is instructed to keep private details out of search queries. This does not redact the images or transcript. Camera and audio mocks alone still allow paid AI and search requests. Use `TELE_OFFLINE=1` for offline practice.

The app keeps transcripts, notes, summaries and preferences in `~/tele/state/sessions.sqlite3`, without an automatic expiry date. It does not add raw audio or frames to that history. Protect access to the device account as the database is unencrypted.

```sh
cd ~/tele
QT_QPA_PLATFORM=offscreen .venv-tts/bin/python -m unittest discover -s tests -v
```

[Device server](server/) · [Helper client](client/) · [Pages](docs/) · [Contributor guide](AGENTS.md) · [GPL-3.0](LICENSE) · [Third-party notices](docs/licenses.md)
