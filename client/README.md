# Tele Helper web client

The public helper page is [Tele Helper](https://tele-helper.xoild.chatgpt.site/). The app uses the Sites Vinext starter with a Worker API and one D1 table. React and Lucide provide the desktop interface. The public repository includes a portable manifest without the production project ID or secrets.

## Connection lifecycle

- The Pi initiates polling only after local consent. It checks for an offer every two seconds for up to five minutes. Each consent accepts at most one call.
- The helper signs in at the family’s HTTPS origin. A fresh challenge expires after 60 seconds. The browser derives a verifier from the account name, a zero byte and the password, using PBKDF2-HMAC-SHA256 with a random salt and 600,000 iterations. It signs the one-use challenge with HMAC-SHA256. The Worker verifies the proof and issues a 30-minute bearer token kept in browser memory. The login form does not send a plaintext password. This mechanism requires a trustworthy HTTPS page and does not replace strong device credentials.
- The Worker accepts one pending offer at a time. An authenticated Pi takes the offer and submits one answer. The helper consumes the answer. The offer expires after 45 seconds and the answer after 35 seconds. D1 expiry is checked on reads. Unclaimed expired rows are removed on a subsequent challenge or login. SDP can contain candidate network addresses. Do not log request bodies.
- ICE tries direct connectivity with a STUN server. There is no TURN fallback or open inbound HTTP listener on the Pi. Some carrier, enterprise and symmetric NAT networks will fail. Once connected, signaling polling stops. DTLS/SRTP carries media and the WebRTC data channel carries commands. A helper session token expiring does not end an already established call.
- Video is 480×960. Pointer coordinates are fractions of the frame. The `guide` channel accepts `point` with `x,y`, `box` with `x,y,w,h`, `clear`, and `note` with up to 140 characters. Only receipt of `note-ok` changes the note control to delivered. A lost connection requires new consent.
- With real audio enabled, each speaker's non-silent audio is transcribed in chunks of up to 15 seconds on the Pi using the configured OpenAI service. The device stores text and a session summary. Mock audio sends silence, consumes incoming audio without playback and records only the helper’s notes.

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

Use Node 22.13 or later. In this directory run:

```sh
npm ci --include=dev --include=optional
npx tsc --noEmit
npm run build
node --import ./scripts/sites-env.mjs ./node_modules/wrangler/bin/wrangler.js d1 execute DB --local --config dist/server/wrangler.json --persist-to .wrangler/state --file drizzle/0000_spotty_cargill.sql
npm run dev
```

Apply each migration once. Supply disposable test secrets through local Worker bindings, never a production verifier. Without the three settings the API returns 503. With test settings, verify that unauthenticated offer and answer requests fail, a consumed challenge cannot be reused, and no signaling requests occur while sending a note on an established connection. Use the Sites publishing workflow to save the matching source commit and deployment archive. GitHub Pages hosts the introduction separately.

[Source](../README.md) · [한국어 안내](../README.ko.md) · [Notices](../docs/licenses.md)
