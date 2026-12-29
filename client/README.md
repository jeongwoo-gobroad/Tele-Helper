# Tele Helper web client 1.5.2

The public helper page is [Tele Helper](https://tele-helper.xoild.chatgpt.site/). The app uses the Sites Vinext starter with a Worker API and one D1 table. React and Lucide provide the desktop interface. The public repository includes a portable manifest without the production project ID or secrets.

**소유자용 SSH 관리**는 [컴퓨터 등록과 접속 안내](maintenance/README.md)를 따르세요. 이 기능을 직접 활성화하면 등록한 컴퓨터에서 부모님의 통화나 화면 공유 없이 기기를 관리할 수 있습니다. 관리 도구는 카메라와 마이크를 사용하지 않으며 기기의 기존 SSH 로그인 정책이 적용됩니다.

## 기기 관리

기기에서 **가족한테 지원받기 → 기기 관리**로 음성 통화를 시작합니다. 웹에서 로그인한 뒤 **연결하기 → 기기 조작 요청**을 누르세요. 기기에서 **이번 통화만 허용**을 누르면 앱 화면이 열립니다. 화면에서 설정을 누르거나 이력 목록과 상세 내용을 읽을 수 있습니다. 마우스 휠이나 아래의 이동 버튼으로 긴 이력을 넘기세요. 카메라 설정을 열면 미리보기가 보이고 주변까지 범위를 넓힐 수 있습니다. 비밀번호, 전원 끄기와 재부팅, 디버깅, 외부 링크, 예약 발송과 새 AI 요청은 차단합니다. 웹의 **조작 끝내기**나 기기의 **조작 중지**로 통화를 유지하면서 앱 공유만 끝낼 수 있습니다. 통화 전체를 마치려면 **연결 종료**를 누르세요.

## 폰 관리

부모님 화면의 ‘가족’ 자리에는 기기의 [표시 이름](../docs/services.md#가족-이름-설정)이 나옵니다. 헬퍼 웹에서 이 값을 설정할 필요는 없습니다.

1. 부모님이 이어폰을 연결하고 카메라에 비칠 사적인 물건을 치운 뒤 **가족한테 지원받기 → 폰 관리**를 누릅니다. 비밀번호나 인증번호를 입력하기 전에 공유를 끝냅니다.
2. 헬퍼는 PC나 Mac의 브라우저에서 위 HTTPS 주소를 확인하고 로그인합니다. **연결하기**를 누른 뒤 마이크 사용을 허용하면 양방향으로 대화할 수 있습니다. 권한을 바로 허용하지 않아도 화면과 부모님 소리는 받을 수 있습니다.
3. **직접 연결됨** 또는 **중계 연결됨**을 확인합니다. **가리키기**로 위치를 짚거나 **칸 표시**를 선택해 원하는 칸을 누릅니다. **자동**은 화면의 복잡도에 따라 열 수를 고릅니다. 열 수를 직접 선택해도 행 수는 현재 영상 영역의 비율에 맞춰 달라집니다. 화면을 실제로 누르는 사람은 부모님입니다.
4. 메모를 입력하고 **메모 보내기**를 누릅니다. **전달됨**은 기기가 메모를 받았다는 뜻입니다. 부모님의 열람 여부는 별도로 확인하세요. 기기에는 가장 최근 메모가 표시됩니다.
5. 브라우저의 **연결 종료**, 부모님 기기의 **공유 끝내기** 또는 **홈**으로 통화를 끝냅니다. 다시 연결할 때는 기기에서 새로 동의합니다. 공용 PC에서는 **로그아웃**까지 마칩니다.

### 카메라 범위

폰 관리에서 기기의 **설정 → 카메라**에 저장한 범위와 회전이 적용됩니다. 기본은 전체 화면입니다. 부모님이 손으로 휴대전화를 가려도 영상이 확대되거나 돌아가지 않습니다. **공유 전에 휴대전화 주변의 사적인 물건을 치워 주세요.** 위치 표시는 영상의 같은 자리에 남습니다. 휴대전화를 옮기면 다시 짚어 주세요.

### 통화 중 소리 확인하기

1. 통화 패널의 마이크 목록에서 실제로 말할 장치를 고르세요. Windows의 기본 마이크와 통신용 마이크는 다를 수 있습니다. 출력 선택을 지원하는 브라우저에서는 스피커 목록도 표시됩니다.
2. 내가 말할 때 **송신 소리 감지**와 **부모님 기기에 소리 도착**을 확인하세요. 상대가 말할 때는 **수신 소리 감지**가 표시됩니다. **조용함**은 신호가 작다는 뜻이고, **신호 없음**은 패킷이 멈춘 상태입니다. 실제로 들리는지는 서로 확인하세요.
3. **소리 다시 연결**을 누르면 영상을 유지하고 수신 재생을 다시 시작합니다. 켜져 있는 마이크만 같은 장치로 다시 연결합니다. 꺼 둔 마이크는 그대로 둡니다.

연결에 성공한 명시적 선택만 해당 사이트의 브라우저 저장소에 장치 ID로 기억합니다. 저장한 마이크를 찾지 못하면 다른 장치를 직접 고르세요. 음량 0, 음소거, 재생 오류는 재생 차단으로 표시합니다. 탭이나 컴퓨터 자체의 음소거는 브라우저 안에서 확인할 수 없습니다.

- **부모님이 내 목소리를 듣지 못할 때** · 마이크 그림 옆 상태를 확인하세요. 브라우저의 사이트 권한에서 마이크를 허용한 뒤 마이크 버튼을 누릅니다. 목록이 보이면 사용할 마이크를 고르세요. 처음에 권한을 거절했거나 장치가 빠졌더라도 통화 중에 다시 시도할 수 있습니다.
- **부모님 소리가 들리지 않을 때** · 재생이 차단됐다는 안내가 나오면 브라우저의 소리 권한을 확인하고 **소리 켜기**를 누르세요. 재생 중으로 표시돼도 컴퓨터의 출력 장치와 음량, 부모님 기기의 마이크를 확인하세요.
- **부모님 기기에서 이어폰이 빠졌을 때** · 기기는 통화를 시작할 때 고른 USB 장치만 사용합니다. 다시 꽂고 [녹색 헤드셋](../docs/hardware.md#usb-이어폰과-마이크)이 보이면 부모님이 공유에 다시 동의하고 헬퍼도 새로 연결합니다. 디버깅을 켠 연습 모드에서는 화면과 메모로만 안내할 수 있습니다.

## 와이파이나 인터넷 주소가 바뀔 때

처음 연결할 때와 같은 방법으로 시작하세요. 두 기기가 연결할 때마다 현재 네트워크에서 통신할 주소를 새로 찾습니다. 집의 공인 IP나 기기의 내부 IP를 입력할 필요가 없습니다.

- **공유 요청을 기다리는 중** 부모님 기기의 인터넷이 잠시 끊겨도 처음 동의한 시점부터 5분 동안 새 요청을 기다립니다. 홈을 누르면 대기를 중단합니다. 헬퍼의 연결 요청이 만료됐다면 기기에서 계속 기다리고 있는지 확인하고 **연결하기**를 다시 누르세요.
- **통화 중** 브라우저가 일시적인 끊김을 감지하면 **연결 확인 중**을 표시합니다. 최대 10초 동안 이전 영상을 숨기고 가리키기, 칸 표시와 메모 전송을 멈춥니다. 같은 연결이 살아나면 이어서 안내할 수 있습니다. 기다리는 중에도 **연결 종료**를 누를 수 있습니다.
- **통화가 종료되면** 부모님이 공유를 다시 시작한 뒤 헬퍼가 연결합니다. 새 망에서 직통 연결이 막히면 아래의 중계 연결을 시도하세요. 관리용 SSH가 끊긴 경우에는 [새 연결 정보를 발급](maintenance/README.md#네트워크가-바뀌면)받으세요.

## 직접 연결이 어려울 때

일부 통신사나 회사 네트워크에서는 직접 연결이 실패할 수 있습니다. 브라우저 대기 화면에서 **직접 연결이 안 될 때 → 중계 설정 열기**를 눌러 신뢰하는 TURN 제공사의 단기 인증 JSON 파일을 선택합니다. **중계 서버** 옆의 도메인을 제공사 안내와 대조하고, 부모님이 공유를 시작하면 **연결하기**를 누릅니다. 중계 연결은 직접 연결 실패 시 자동으로 시작되지 않습니다.

브라우저는 선택한 파일을 로컬에서 해석하고 설정을 메모리에 둡니다. 통화 종료 후에도 설정이 유지됩니다. **직접 연결로 전환**, 로그아웃 또는 새로고침으로 해제합니다. 다운로드한 원본 파일은 컴퓨터에 남습니다. 만료된 인증은 제공사에서 갱신한 파일을 다시 선택하세요.

- 파일은 최대 16 KiB의 JSON 객체입니다. `urls`에는 한 개의 TURN 주소 또는 주소 배열을 넣고 `username`과 `credential`에는 임시 사용자 이름과 임시 암호를 넣습니다. 각 문자열은 1~1,024자이며 공백과 ASCII 제어 문자를 넣을 수 없습니다.
- [파일 해석 코드](app/turn.ts)는 `turn:` 및 `turns:`의 도메인 주소를 선별합니다. 사용 가능한 주소들은 같은 호스트여야 합니다. UDP를 우선하고 하나의 주소만 선택합니다. 포트는 1~65535 범위이며 `turns:`와 UDP 조합, IP 주소, 일부 로컬 도메인은 제외합니다. 주소 형식을 검사해도 운영자의 신뢰성이나 실제 연결 가능성까지 확인할 수는 없습니다.
- 파일과 TURN 계정 정보는 Sites의 연결 API에 업로드하지 않습니다. 브라우저가 TURN 서버에 인증하며, 이 서버를 통해 암호화된 통화 트래픽이 이동합니다. 운영자는 네트워크 주소, 연결 시간과 트래픽 양을 관찰할 수 있고 요금을 부과할 수 있습니다. 단기 인증 전용 파일만 사용하세요. 장기 API 키, 로그인 비밀번호, 기기 설정 파일을 선택하거나 저장소에 올리지 마세요.
- 브라우저 쪽에서만 TURN을 사용합니다. 기기 쪽에서 필요한 외부 UDP 통신이 차단된 환경에서는 중계도 실패할 수 있습니다. 이 경우 다른 네트워크에서 다시 시도합니다.

## Support call lifecycle

- The touch app initiates call polling only after local consent. It checks for an offer every two seconds for up to five minutes. During a temporary network outage or HTTP 502, 503 or 504 it waits 2, 4 and then 8 seconds between checks. A successful check restores the regular interval. Recovery never extends the deadline. Each consent accepts at most one call. An answer is sent only once.
- Both peers gather fresh ICE candidates on every new connection. During a WebRTC `disconnected` event the browser hides the frozen frame and blocks annotation and note sends for up to 10 seconds. The same peer returning to `connected` resumes guidance. A timeout, terminal failure, channel closure or manual hangup ends the session. A new call needs new consent.
- The helper signs in at the family’s HTTPS origin. A fresh challenge expires after 60 seconds. The browser derives a verifier from the account name, a zero byte and the password, using PBKDF2-HMAC-SHA256 with a random salt and 600,000 iterations. It signs the one-use challenge with HMAC-SHA256. The Worker verifies the proof and issues a 30-minute bearer token kept in browser memory. The login form does not send a plaintext password. This mechanism requires a trustworthy HTTPS page and does not replace strong device credentials.
- The Worker keeps one pending offer. A newer offer replaces an unclaimed one, so use one helper tab at a time. An authenticated Pi takes the offer and submits one answer. The helper consumes the answer. The offer expires after 45 seconds and the answer after 35 seconds. D1 expiry is checked on reads. Unclaimed expired rows are removed on a subsequent challenge or login. SDP can contain candidate network addresses. Do not log request bodies.
- By default, both peers use STUN to discover direct routes. Selecting a trusted TURN file switches the browser to relay-only ICE. It checks for a relay candidate before submitting the offer. The Pi continues to use STUN. The browser requests `max-bundle` for video, audio and the data channel. There is no inbound HTTP listener on the Pi. Signaling polling ends on receipt of the answer. Sites does not carry media or guide commands. An expired helper token does not end an established call.
- The browser [reserves two-way audio](app/call-audio.ts) with a `sendrecv` transceiver, even if microphone access is pending or denied. It waits up to four seconds for the initial request before proceeding with the offer. A later grant or input selection attaches the track with `replaceTrack()`. Incoming audio has a separate playback control. A playing track can still carry silence.
- In USB mode the Pi waits briefly for the headset to become available and pins each endpoint for the call. A missing or disconnected endpoint silences that direction. Reconnect the headset and start a new call with fresh consent. With real audio enabled, the Pi submits each speaker's non-silent audio in chunks of up to 15 seconds to the configured OpenAI service for transcription. The device stores text and a session summary. Mock audio sends silence, consumes incoming audio without playback and records only the helper’s notes.

## Guide channel and phone geometry

### Device control

Device calls have audio and an ordered `guide` channel. They have no camera track. The web helper sends `device-request` and waits for a local grant. The Pi sends `type: "device"` with a state (offline, idle, pending or active) and monotonic version. Only active packets include a base64 JPEG of the restricted Qt view. The browser sends `device-tap` with the displayed version and normalized x and y in [0, 1), or `device-scroll` with that version and direction −1 or 1 for history. The Pi accepts only current, allowlisted actions. History is read-only. The camera editor alone opens a preview. A pending request expires after 30 seconds. Idle control expires after 180 seconds. Either peer can revoke access, including via `device-stop`. Disconnect invalidates the grant. End the call and choose the other mode on the Pi to switch.

### Phone annotations

The browser creates one ordered WebRTC data channel named `guide`. Both peers use the full 480×960 video frame as the coordinate system, with the origin at the upper left. The horizontal values `x,w` are fractions of the frame width and `y,h` are fractions of its height. An annotation describes a location on the image and never injects an input event into the phone.

|Direction|Payload|Effect|
|---|---|---|
|Pi → browser|`{"type":"grid","x":0.025,"y":0.0875,"w":0.95,"h":0.8239583333333333,"columns":4,"fullFrame":true,"revision":0}`|The demo frame fits into 456×791 px of the 480×960 video. The four-column grid has seven rows and excludes the padding. The center of the Photos icon is in C3.|
|Pi → browser|`{"type":"grid","missing":true}`|Clear the mark and suspend pointer and box placement until valid geometry arrives. Sent when there is no camera image and as a reset before a new revision.|
|Browser → Pi|`point` with `x,y,revision`, or `box` with `x,y,w,h,revision`|Show the point or cell for this view. The browser ignores clicks in the margins.|
|Browser → Pi|`{"type":"clear","revision":0}`|Remove the current mark for this view.|
|Browser → Pi|`note` with a nonempty `text`|Deliver up to 140 characters to the device.|
|Pi → browser|Literal string `note-ok`|Acknowledge a note in send order. The browser marks it delivered only if the draft revision still matches.|

The Pi checks for geometry changes about twice per second. The browser waits for valid geometry before accepting marks. Current devices send the oriented frame after any saved crop and rotation with `fullFrame: true`. This includes portrait and landscape frames. Automatic mode uses 2, 4 or 8 columns according to scene detail. Both peers compare the two neighboring integer row counts and choose the one that makes cells closest to square, capped at 24 rows. The browser rejects out-of-frame rectangles and still accepts earlier phone crops with a height-to-width ratio of 1 to 3.

The Pi increments `revision` when the camera frame dimensions change. Both peers clear old marks at that point. An obscured phone or a change in grid density leaves the existing marks in place. The browser echoes the current revision on pointer, box and clear messages. The Pi ignores marks from a previous revision. For compatibility, the browser omits this field when an earlier Pi supplies no revision. The Pi also sends a reset before updated geometry so earlier browsers discard the old mark.

See [browser geometry](app/grid.ts), [camera geometry](../server/tele/vision.py) and [Pi signaling and commands](../server/tele/remote.py).

## Optional owner maintenance

[Owner setup and quick start](maintenance/README.md) covers computer registration, SSH host key pinning, direct and TURN modes, the single-client listener, and revocation. The [maintenance dialog](app/maintenance.tsx) issues pairing information for the installed `tele-ssh` command. The browser never opens a shell. Enabling the separate [user service](../server/deploy/tele-maintenance.service) lets the Pi accept signed owner requests without starting the touch app. Disabling the service terminates this maintenance path independently of calls.

The [Worker](app/api/link/route.ts) uses the existing `POST /api/link` endpoint and a separate `ssh:` namespace in the D1 mailbox. All requests below use JSON with an `action` field and the corresponding bearer credential. The browser, CLI and Pi have distinct roles.

|Action|Caller and inputs|Result and lifetime|
|---|---|---|
|`ssh-issue`|Signed-in helper browser|Returns a 32-character hexadecimal `id` a 64-character hexadecimal `password` and `ttl` in seconds, capped by the remaining login time. The Worker stores a SHA-256 digest of the password. A ticket can start one offer within 180 seconds. The shared device limit is six issues per minute.|
|`ssh-offer`|CLI with ticket password, `id`, `sdp`, `stamp` and `signature`|Atomically changes an unused ticket to a pending offer for 60 seconds.|
|`ssh-claim`|Pi with device token|Returns `{"waiting":true}` or takes one offer and returns its four fields. The Pi has 45 seconds to submit an answer.|
|`ssh-answer`|Pi with device token, `id` and `sdp`|Makes one answer available for 45 seconds.|
|`ssh-poll`|CLI with ticket password and `id`|Returns `{"sdp":null}` while waiting. A successful read returns the answer as `sdp` and consumes it.|
|`ssh-cancel`|Issuing browser session and `id`|Invalidates an unused ticket, an outstanding request or an unconsumed answer.|

Each stage is capped by the issuing helper session's expiry. Closing the dialog requests cancellation. Logout invalidates all outstanding tickets for that browser session. An established transport continues until the local client exits, the device service stops, the network fails or the one-hour stream limit is reached. An expired or consumed ticket cannot reconnect it.

The Worker checks the Unix timestamp within 60 seconds and the format of the 128-character lowercase hexadecimal signature. The [device](../server/tele/maintenance.py) verifies the Ed25519 signature against its registered owner key, requires a timestamp within 75 seconds and rejects a repeated ticket during that window. The [signed message](../server/tele/ssh_link/__init__.py) consists of the channel label, ticket ID, timestamp and SHA-256 digest of the exact offer SDP, separated by newlines. Keep both clocks synchronized.

Offer and answer allow one WebRTC application media section, up to 44,000 characters of SDP and no audio or video. The Pi accepts one reliable ordered data channel named `tele-ssh-v1`, connecting it only to the Pi's existing OpenSSH service on `127.0.0.1:22`. Sites handles signaling. SSH authentication and shell traffic pass through the resulting WebRTC transport. Keep owner keys, pairing passwords, TURN files, bearer tokens and raw SDP out of logs, builds and version control.

## 사이트를 새로 운영할 때

이 코드는 헬퍼 한 명과 기기 한 대를 기준으로 합니다. Sites에 새 프로젝트를 등록하고 배포용 사본의 `.openai/hosting.json`에 발급받은 `project_id`와 `"d1": "DB"`를 설정합니다. Sites에서 제공하는 비밀 환경변수 설정에 아래 세 값을 넣고 배포합니다. 값은 로컬의 신뢰할 수 있는 비밀 관리 환경에서 생성하고 보관하세요.

|Sites 비밀값|내용|
|---|---|
|`LOGIN_SALT`|무작위 20바이트를 소문자 16진수 40자로 표현한 문자열|
|`LOGIN_VERIFIER`|아래 파생식의 64자리 소문자 16진수 결과. 이 값 자체로 로그인 증명을 만들 수 있으므로 비공개 유지|
|`DEVICE_TOKEN`|기기 전용 무작위 32바이트를 소문자 16진수 64자로 표현한 값|

```python
import hashlib
import secrets
from getpass import getpass

username = input("Helper ID ").strip()
password = getpass("Password ")
salt = secrets.token_hex(20)
verifier = hashlib.pbkdf2_hmac(
    "sha256", (username + chr(0) + password).encode(), salt.encode(), 600_000
).hex()
device_token = secrets.token_hex(32)
```

Pi의 `~/tele/.env`에는 `TELE_SITE`를 배포된 HTTPS 주소로, `TELE_DEVICE_TOKEN`을 위의 기기 전용 값으로 설정합니다. 헬퍼 계정과 운영체제 계정은 별도로 관리합니다. 동일한 로그인 정보로 초기화했더라도 한쪽 비밀번호 변경은 다른 쪽에 반영되지 않습니다. 신규 설치에서는 별도 비밀번호를 권장합니다. 재발급 시 기존 세션도 만료시키고 기기와 서버가 같은 값을 쓰도록 맞추세요.

## Build and check

Use Node 24 for the TypeScript module tests. The app build requires Node 22.13 or later. Run these commands from `client/`.

```sh
npm ci --include=dev --include=optional
node --test test/*.test.mjs
npx tsc --noEmit
npm run build
node --import ./scripts/sites-env.mjs ./node_modules/wrangler/bin/wrangler.js d1 execute DB --local --config dist/server/wrangler.json --persist-to .wrangler/state --file drizzle/0000_spotty_cargill.sql
npm run dev
```

Apply each migration once. Supply disposable test secrets through local Worker bindings, never a production verifier. Without the three settings the API returns 503. With test settings, verify that unauthenticated offer and answer requests fail, a consumed challenge cannot be reused, and no signaling requests occur while sending a note on an established connection. Use the Sites publishing workflow to save the matching source commit and deployment archive. GitHub Pages hosts the introduction separately.

[Link tests](test/link.test.mjs) run the route against an in-memory SQLite database created from the existing migration. They cover pairing, concurrent requests, expiry, cancellation, logout, rate limits and isolation from calls. They use temporary bindings and do not contact Sites, open SSH or verify the device's owner key.

For an end-to-end check, use synthetic video and audio, then repeat with fresh device consent for each route. Inspect the selected candidate pair via `RTCPeerConnection.getStats()`. In relay mode the selected browser candidate must be `relay`. Check decoded frames and non-silent test audio in each direction. Test denied microphone access followed by a retry, a change of input and blocked playback. Verify that margins reject clicks, the same grid cell appears on both screens and covering the phone leaves the field of view and pointer coordinates unchanged. Changing the camera resolution should clear the mark. Check that a note is acknowledged and either side can hang up. Test separate networks when assessing direct internet reachability. A same-router session with a public candidate can still use NAT loopback. Keep raw SDP, addresses, application tokens, TURN files and private media out of logs and screenshots.

[Source](../README.md) · [한국어 안내](../README.ko.md) · [Notices](../docs/licenses.md)
