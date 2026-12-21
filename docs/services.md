# AI, 음성, 예약 메일 연결

라즈베리파이의 `~/tele/.env`는 본인만 읽고 쓸 수 있도록 권한을 `0600`으로 설정합니다. 인증 파일, 개인 이메일 주소, API 키를 저장소에 올리지 마세요. 헬퍼 웹에는 이 값이 필요하지 않습니다.

## Windows에서 Gmail 연결

**인증 도구는 메일을 발송하지 않습니다.** 기기에서 요청 내용과 날짜를 확인하고 전송해야 합니다. 메일이 접수되어도 상대의 회신을 받아야 약속이 확정됩니다.

Windows의 PowerShell에서 저장소의 `server` 폴더로 이동합니다. Python 3.11 이상을 사용하세요. 이 PC에서 기기에 SSH로 처음 연결한다면 실제 기기와 호스트 키를 대조해 `~/.ssh/known_hosts`에 등록합니다. `PI_HOST`와 `PI_USER`는 기기의 주소와 로그인 이름으로 바꿉니다.

```powershell
python -m pip install requests paramiko
```

### Google 로그인으로 연결할 때

1. 보내는 Gmail 계정으로 [Google Cloud 개인용 설정](https://console.cloud.google.com/auth/overview/personal)을 엽니다. 개인용 프로젝트를 선택하거나 새로 만들고 **Desktop app**을 고릅니다. 생성 화면에서 **Download JSON**을 눌러 파일을 프로젝트 폴더 밖에 저장합니다. 이 프로젝트에는 만든 계정 한 개만 로그인할 수 있습니다. [개인용 설정 안내](https://support.google.com/cloud/answer/15544987)
2. 같은 프로젝트의 [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com)를 사용 설정합니다. 기존 일반 프로젝트를 쓴다면 Google Auth Platform의 Clients에서 Desktop app을 만들고, 테스트 상태라면 발신 계정을 테스트 사용자로 등록합니다. [Google 설정 안내](https://developers.google.com/workspace/gmail/api/quickstart/python)
3. 다운로드한 파일 이름과 위치에 맞춰 아래 명령을 실행합니다. SSH 비밀번호를 입력한 다음 브라우저에서 발신 계정으로 로그인해 동의합니다.

```powershell
python -m tele.services.setup_mail --host PI_HOST --user PI_USER --oauth "$HOME\Downloads\client_secret.json" --restart
```

브라우저의 동의 결과를 이 PC의 `127.0.0.1` 임시 포트에서 5분 동안 기다립니다. [PKCE와 일회용 상태값](https://developers.google.com/identity/protocols/oauth2/native-app)을 사용합니다. 권한은 `openid email`과 [`gmail.send`](https://developers.google.com/workspace/gmail/api/auth/scopes)입니다. [발신 주소 검증](https://developers.google.com/identity/openid-connect/openid-connect)을 거쳐 클라이언트 정보와 갱신 토큰을 기기의 `~/tele/.gmail.json`에 보관합니다. 매번 발신 계정을 재확인하고 [Gmail API](https://developers.google.com/workspace/gmail/api/guides/sending)로 메일을 보냅니다. 받은편지함을 읽거나 일정을 생성하지 않습니다.

### Google 로그인을 사용할 수 없을 때

[Google의 앱 비밀번호 안내](https://support.google.com/accounts/answer/185833?hl=ko)에 따라 보내는 Gmail에서 2단계 인증을 켭니다. [앱 비밀번호 관리](https://myaccount.google.com/apppasswords)에서 기기 이름을 넣어 새 앱 비밀번호를 발급합니다. 보안 키만 사용하거나 조직 정책 또는 고급 보호가 적용된 계정은 메뉴가 없을 수 있습니다. 그런 경우 위의 Google 로그인 경로를 이용하세요.

```powershell
python -m tele.services.setup_mail --host PI_HOST --user PI_USER --restart
```

숨김 입력란에 먼저 기기 SSH 비밀번호를, 다음에 **Google에서 발급한 16자리 앱 비밀번호**를 입력합니다. 일반 Google 비밀번호는 쓰지 마세요. 비밀번호를 채팅이나 명령줄에 붙여 넣지 마세요. 도구는 [Gmail SMTP](https://developers.google.com/workspace/gmail/imap/imap-smtp)의 TLS 포트 465에서 인증하고 기기의 `~/tele/.gmail-app-password`에 저장합니다. 계정 비밀번호를 변경하면 앱 비밀번호가 취소될 수 있습니다.

### 연결 후 확인

- 두 경로 모두 `~/tele/.env`의 `TELE_GMAIL_FROM`, `TELE_GMAIL_TO`를 사용합니다. 누락된 주소만 입력받습니다. 인증 정보와 설정을 SFTP로 각각 임시 파일에 쓴 뒤 교체하며 권한은 `0600`입니다. 인증 수단을 바꾸면 이전 파일과 Google에서 발급한 이전 권한도 직접 정리하세요.
- `--restart`는 진행 중인 통화를 끊을 수 있습니다. 통화가 끝난 뒤 적용하려면 이 옵션을 빼고 기기에서 `systemctl --user restart tele-helper.service`를 실행합니다.
- `TELE_OFFLINE=1`이나 `TELE_MOCK_AUDIO=1`인 상태에서는 예약 메일을 발송하지 않습니다. 장치를 연결한 뒤 실제 음성을 확인하고 두 값을 `0`으로 바꾼 다음 앱을 다시 시작하세요.
- 전송 결과를 알 수 없다는 안내가 나오면 보낸편지함과 수신 여부부터 확인합니다. 프로그램은 메일이나 유료 AI 요청을 자동 재전송하지 않습니다.

## 모델과 비용

2026년 12월 21일에 공개된 표준 요금 기준입니다. 계정별 권한과 요금은 [공식 요금표](https://developers.openai.com/api/docs/pricing)를 확인하세요. 모델 선택은 가격과 지원 기능을 바탕으로 했습니다. 이 기기에서 실제 오디오와 화면으로 품질을 비교한 결과는 없습니다.

| 용도 | 기본 모델 | 단가와 선택 근거 |
|---|---|---|
| 음성 인식 | [gpt-transcribe](https://developers.openai.com/api/docs/models/gpt-transcribe) | 녹음 1분당 USD 0.0045. [파일 전사 가이드](https://developers.openai.com/api/docs/guides/speech-to-text)의 현재 권장 모델이며 구형 미니 전사 모델은 2027년 2월 26일 종료 예정 |
| 읽어 주기 | [gpt-realtime-2.1-mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini) | 출력 음성 100만 토큰당 USD 20. 텍스트 요금 별도. 기존 음성 합성 모델은 [2027년 1월 6일 종료 예정](https://developers.openai.com/api/docs/guides/text-to-speech)이어서 저비용 Realtime 모델로 낭독 |
| 휴대전화 화면, 대화, 학습, 요약 | [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | 짧은 문맥의 입력·출력 100만 토큰당 USD 0.10·0.50. 화면 입력, 웹 검색, 구조화 응답을 함께 지원 |
| 웹 검색 | [Responses API web_search](https://developers.openai.com/api/docs/guides/tools-web-search) | 검색 1천 회당 USD 10과 검색 문맥 요금. 대화 한 차례에 도구 호출 최대 3회 |

`OPENAI_API_KEY`는 기기에서만 읽습니다. 기본 분석 모델은 `TELE_AI_MODEL`, 낭독 음색은 `TELE_VOICE`로 바꿀 수 있습니다. 기본 음색은 `marin`입니다. 모델을 바꿀 때 이미지, 검색, 구조화 응답과 낮은 추론 강도 지원 여부를 확인하세요.

## 입력과 출력

`tele.services.Services`는 동기 호출입니다. Qt 화면을 멈추지 않도록 네트워크와 장치 호출은 작업 스레드에서 실행합니다. 예외는 화면에 표시할 수 있는 `ServiceError`로 전달합니다.

- `start_recording()`, `stop_recording()`, `cancel_recording()`으로 최대 90초 동안 ALSA 기본 마이크의 16 kHz 모노 PCM16을 녹음하거나 버립니다. 익명 임시 파일을 닫은 뒤 반환하는 형식은 WAV입니다. `transcribe(wav, language)`는 녹음을 전송하고 전사문을 반환합니다. 영어·일본어 연습에는 한국어와 선택 언어 힌트를 함께 보냅니다.
- `ask(mode, messages, **options)`에는 `role`이 `user` 또는 `assistant`이고 `content`가 문자열인 기록을 넣습니다. 마지막 질문을 포함해 최근 19개와 첫 발화를 각 2천 자까지 보냅니다. 출력은 `text`, `cell`, `chart`, `unit`, `sources`입니다. 사용하지 않는 문자열과 배열은 비어 있습니다.
- `assist`에는 기기가 자르고 격자를 그린 현재 JPEG 한 장과 `grid=(열, 행)`이 필요합니다. 2×4, 4×8, 8×16을 지원합니다. A1은 왼쪽 위, B3은 왼쪽에서 두 번째 열 위에서 세 번째 행입니다. 허용된 칸만 표시하며, 칸이 비어 있으면 아무 곳도 가리키지 않습니다. 이미지와 전사문이 외부 API로 전송되므로 비밀번호나 민감한 정보가 보일 때는 지원을 중단하세요.
- `chat`에는 이미지를 보내지 않습니다. 모델이 필요에 따라 웹 검색을 선택합니다. 최신 정보는 검색하도록 지시하며, 출처 주석이 없으면 도구가 참고한 자료를 표시합니다. 검색했는데 출처가 하나도 확인되지 않으면 답변을 보류합니다. 비교 가능한 같은 단위 수치 2~6개만 그래프로 넘깁니다.
- `learn`은 영어·일본어, 초급·하·중, 인사·식당·길 찾기·쇼핑·호텔·병원·공항·취미를 조합합니다. `language`, `level`, `situation`에는 화면 메뉴 문자열을 그대로 전달합니다.
- `summary(mode, messages)`는 첫 10개와 최근 190개 발화를 최대 각 2천 자까지 사용합니다. 해결 여부를 대화에서 확인하도록 지시하고 `title`과 `summary`를 반환합니다. Responses 요청은 `store=false`를 사용합니다. 이는 API 제공자의 모든 데이터가 즉시 삭제된다는 보장이 아닙니다.
- `speak(text)`는 최대 1천 자를 [Realtime WebSocket](https://developers.openai.com/api/docs/guides/realtime-conversations)으로 보내고, 합성이 완료된 24 kHz 모노 PCM16을 ALSA 기본 장치에서 재생합니다. `stop_speaking()`은 수신과 재생을 취소합니다. 생성 음성이라 문구가 달라질 수 있습니다. 화면의 안내도 함께 확인하세요.
- `reserve(topic, slot)`은 음성으로 확인한 요청과 한국 시간대를 보냅니다. OAuth 경로는 Gmail 메시지 ID, SMTP 경로는 발송한 메시지의 Message-ID를 반환합니다. 두 값 모두 수신 확인 또는 일정 승인 증빙으로 사용하지 않습니다.

## 장치가 없을 때

`TELE_MOCK_AUDIO=1`이면 녹음은 유효한 24 kHz 시험용 WAV, 전사는 `TELE_MOCK_TRANSCRIPT` 또는 언어별 예시, 출력은 메모리의 `last_pcm` 시험 신호와 `last_spoken` 텍스트로 대체합니다. AI 분석 호출은 별도로 동작하므로 유료 요청을 피하려면 `TELE_OFFLINE=1`도 켭니다. 이 설정은 위 서비스의 네트워크 사용을 막으며 원격 연결 모듈에는 적용되지 않습니다.

```powershell
python -m unittest discover -s tests -p test_services.py -v
python -m unittest discover -s tests -p test_models.py -v
```

위 명령은 `server`에서 실행합니다. 테스트는 외부 요청, 마이크, 스피커, SSH와 메일 전송을 대체합니다. 두 번째 명령은 실제로 직렬화된 HTTP 요청과 모의 WebSocket 이벤트를 검사합니다. 검색 중간 안내를 제외하고 [최종 답변 JSON](https://developers.openai.com/api/docs/guides/structured-outputs)에서 문구와 그래프를 함께 읽는지, 출처가 남는지, 거절 응답이나 불완전한 음성을 잘못 표시하거나 재생하지 않는지 확인합니다. 실제 기기의 음질, 전사 정확도, API 권한, 계정 동의, 메일 수신은 별도 검증이 필요합니다.

## 의존성과 라이선스 범위

- Python 3.11 이상은 [PSF 라이선스](https://docs.python.org/3/license.html)를 따릅니다. [Requests](https://pypi.org/project/requests/)와 [websocket-client](https://pypi.org/project/websocket-client/)는 Apache-2.0이며 [GPLv3 프로젝트에 포함 가능](https://www.apache.org/licenses/GPL-compatibility.html)합니다. 배포 시 원래 라이선스와 고지를 유지하세요.
- 기기에서는 `python3-requests`, `python3-websocket`, `alsa-utils`를 설치합니다. [Debian alsa-utils](https://metadata.ftp-master.debian.org/changelogs/main/a/alsa-utils/stable_copyright)의 GPL-2 도구인 `arecord`, `aplay`는 별도 프로세스로 실행하고 이 저장소에 바이너리를 포함하지 않습니다.
- Windows 설정 도구만 [Paramiko](https://pypi.org/project/paramiko/)를 사용합니다. LGPL-2.1 라이브러리를 별도로 설치하며 라이브러리를 수정하거나 번들로 재배포하지 않습니다.
- Google과 OpenAI는 외부 API입니다. 해당 서비스의 모델 가중치나 코드를 배포하지 않습니다. 계정, 이용 약관, 과금 및 데이터 처리 조건은 프로젝트의 GPL-3.0과 별개입니다.
