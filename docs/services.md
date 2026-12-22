# AI, 음성, 예약 메일 연결

라즈베리파이의 `~/tele/.env`는 본인만 읽고 쓸 수 있도록 권한을 `0600`으로 설정합니다. 인증 파일, 개인 이메일 주소, API 키를 저장소에 올리지 마세요. 헬퍼 웹에는 이 값이 필요하지 않습니다.

## 가족 이름 설정

부모님이 부르시는 이름이나 호칭을 기기의 `~/tele/.env`에 한 줄로 저장하세요. 예시의 ‘가족’을 바꾼 뒤 앱을 다시 시작합니다.

```dotenv
TELE_HELPER_NAME=가족
```

```sh
systemctl --user restart tele-helper
```

- 한글 완성형 또는 영문 알파벳으로 1~6자를 씁니다. 중간의 공백도 한 글자로 셉니다. 설정을 생략하거나 형식이 맞지 않으면 ‘가족’으로 표시합니다.
- 홈의 지원받기와 지원예약, 공유 안내, 통화 메모, 예약 메일 본문과 이력에 쓰입니다. 이미 저장한 이력의 본문과 발송한 메일은 그대로 남습니다.
- 헬퍼 로그인 아이디, SSH 계정, 예약 메일 주소는 바뀌지 않습니다. 공개용 예시 화면은 기기 설정과 관계없이 ‘가족’으로 만듭니다. 실제 이름을 `.env.example`이나 공개 이미지에 넣지 마세요.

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

### 예약 메일이 보내지지 않을 때

Google 로그인과 Gmail API 사용 설정은 별도 단계입니다. Gmail API가 전송을 거절하면 기기에 아래 안내가 나옵니다. 서버의 오류 원문과 계정 정보는 표시하지 않습니다.

| 안내 | 확인할 사항 |
|---|---|
| Gmail API를 켜 주세요 | `403 SERVICE_DISABLED` 또는 `accessNotConfigured`입니다. [Google Cloud](https://console.cloud.google.com/apis/library/gmail.googleapis.com)에서 **로그인용 JSON을 만든 프로젝트**를 선택해 Gmail API를 사용 설정합니다. 설정이 반영된 뒤 예약 내용을 확인하고 다시 보냅니다. |
| 계정 연결 또는 메일 보내기 권한을 확인해 주세요 | 발신 계정이 맞는지, Google 로그인 때 메일 보내기에 동의했는지 확인합니다. 필요하면 위의 연결 도구로 다시 인증합니다. |
| 보낼 수 있는 횟수를 넘었어요 | 사용 한도가 풀릴 때까지 기다립니다. 버튼을 반복해서 누르지 마세요. |
| 예약 설정을 확인해 주세요 | 그 밖의 명시적 거절입니다. 발신자와 수신자 주소, 예약 내용을 확인합니다. |
| 보내졌는지 알 수 없어요 | 전송 중 연결이 끊어지거나 시간이 초과된 경우, 서버 오류가 나거나 메시지 ID 등 유효한 응답을 확인할 수 없는 경우입니다. 중복 발송을 피하려면 보낸편지함과 수신 여부부터 확인합니다. |

메일이나 AI 요청의 전송 결과가 불분명하면 자동으로 다시 보내지 않습니다. 정상적으로 받은 화면 안내의 확신도가 낮을 때는 [조건부 검색](#휴대전화-지원의-조건부-검색)으로 한 번 더 확인합니다.

## 모델과 비용

2026년 12월 21일에 공개된 표준 요금 기준입니다. 계정별 권한과 요금은 [공식 요금표](https://developers.openai.com/api/docs/pricing)를 확인하세요. 모델 선택은 가격과 지원 기능을 바탕으로 했습니다. [공개 화면으로 실행한 결과](benchmarks/README.md)에서 모델별 비용 추정과 검색 방식을 비교했습니다. 실물 카메라나 마이크 품질은 포함하지 않습니다.

| 용도 | 기본 모델 | 단가와 선택 근거 |
|---|---|---|
| 음성 인식 | [gpt-transcribe](https://developers.openai.com/api/docs/models/gpt-transcribe) | 녹음 1분당 USD 0.0045. [파일 전사 가이드](https://developers.openai.com/api/docs/guides/speech-to-text)의 현재 권장 모델이며 구형 미니 전사 모델은 2027년 2월 26일 종료 예정 |
| 기기에서 읽기(기본) | [Kitten TTS 2 Mini](https://huggingface.co/KittenML/kitten-tts-2-mini) | 한국어·일본어·미국 영어를 Pi에서 합성합니다. 낭독용 API 요금은 없습니다. 음성 인식과 AI 답변은 별도입니다. |
| OpenAI로 읽기(선택) | [gpt-realtime-2.1-mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini) | 출력 음성 100만 토큰당 USD 20. 텍스트 요금 별도 |
| 휴대전화 화면, 대화, 학습, 요약 | [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | 짧은 문맥의 입력·출력 100만 토큰당 USD 0.10·0.50. 화면 입력, 웹 검색, 구조화 응답을 함께 지원 |
| 깊은 사고로 요청한 화면 안내, 대화, 학습 | [gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) | 짧은 문맥의 입력·출력 100만 토큰당 USD 2·10. 이미지, 웹 검색, 구조화 응답과 스트리밍을 지원 |
| 웹 검색 | [Responses API web_search](https://developers.openai.com/api/docs/guides/tools-web-search) | 검색 1천 회당 USD 10과 검색 문맥 요금. 한 요청에서 AI 지원과 외국어 연습은 최대 2회, AI 대화는 최대 3회 호출 |

`OPENAI_API_KEY`는 기기에서만 읽습니다. `TELE_AI_MODEL`과 `TELE_DEEP_MODEL`로 모델을 바꿀 때는 이미지, 웹 검색, 구조화 응답, 스트리밍과 해당 추론 강도 지원 여부를 확인하세요. 기기에서 목소리를 고르기 전까지 `TELE_VOICE`가 초기 음색을 정합니다.

### 깊은 사고

AI한테 지원받기, AI와 대화하기, AI와 외국어 학습하기에서 **깊은 사고**를 선택하면 고성능 모델을 사용합니다. 고성능 모델은 답변을 받기까지 시간이 더 걸리고 이용료가 더 들 수 있습니다.

휴대전화 안내에서 **잘 안돼요**를 연속 두 번 누르면 기본 답변을 받은 뒤 **깊은 사고 켜기**와 **그대로 하기** 중 하나를 고를 수 있습니다. 선택은 다음 질문부터 적용하며 이전 질문을 다시 보내지 않습니다. **설정 → 깊은 사고 제안**에서 제안 횟수(`deep_after`)를 1~10회로 조절하거나 0으로 꺼 둘 수 있습니다.

| 서비스 호출 | 모델 설정 | `reasoning.effort` | `max_output_tokens` | 수신 대기 / 스트림 경과 한도 |
|---|---|---|---|---|
| 휴대전화 지원 `assist` 기본 | `TELE_AI_MODEL` 기본값 `gpt-6-luna` | `medium` | 2,400 | 55초 / 90초 |
| 외국어 학습·프리토킹의 자동 시작 요청 (웹 참고와 깊은 사고 꺼짐) | `gpt-6-luna` | `none` | 2,400 | 55초 / 90초 |
| 대화·외국어 후속 발화·검색을 켠 연습·회화 리뷰·요약 | `TELE_AI_MODEL` 기본값 `gpt-6-luna` | `low` | 2,400 | 55초 / 90초 |
| 세 메뉴의 `ask(..., deep=True)` | `TELE_DEEP_MODEL` 기본값 `gpt-6.2-sol` | `high` | 8,192 | 120초 / 180초 |

[추론 강도별 비교 결과](benchmarks/effort.md)에 따라 첫 메시지에 기기가 붙인 `practice`가 있고 대화가 한 건뿐일 때만 위의 자동 시작 규칙을 적용합니다. 외국어 연습에 다른 기본 모델을 지정하면 시작할 때도 `low`를 사용합니다. 서비스는 요청마다 선택값을 받습니다. `deep`을 생략하면 `False`입니다. 이력 요약은 항상 기본 모델과 낮은 추론 강도를 사용합니다. 음성 인식과 낭독 모델은 그대로입니다. 깊은 사고에서도 휴대전화 지원의 조건부 검색과 사진 두 장, 언어 학습 조건, 대화의 웹 참고 및 상품 출처 확인 규칙이 동일합니다.

[출력 한도](https://developers.openai.com/api/docs/guides/reasoning#controlling-costs)에는 추론 토큰도 포함됩니다. 답변이 완성되기 전에 한도를 다 쓰거나 연결이 끊겨도 이미 처리한 분량은 과금될 수 있습니다. 스트림의 경과 시간은 데이터를 받을 때마다 검사합니다. 요청에 실패하면 오류를 표시하고 다른 모델로 자동 전환하거나 재전송하지 않습니다.

## 입력과 출력

`tele.services.Services`는 동기 호출입니다. Qt 화면을 멈추지 않도록 네트워크와 장치 호출은 작업 스레드에서 실행합니다. 예외는 화면에 표시할 수 있는 `ServiceError`로 전달합니다.

- `start_recording()`, `stop_recording()`, `cancel_recording()`으로 최대 90초 동안 ALSA 기본 마이크의 16 kHz 모노 PCM16을 녹음하거나 버립니다. 익명 임시 파일을 닫은 뒤 반환하는 형식은 WAV입니다. `transcribe(wav, language="ko", *, scenario="")`는 녹음을 전송하고 전사문을 반환합니다. 영어·일본어 연습에는 한국어와 선택 언어 힌트를 함께 보냅니다. `scenario`는 모의 전사문을 고르는 데만 씁니다.
- `ask(mode, messages, *, deep=False, on_text=None, **options)`에는 `role`이 `user` 또는 `assistant`이고 `content`가 문자열인 기록을 넣습니다. 마지막 질문을 포함해 최근 19개와 첫 발화를 각 2천 자까지 보냅니다. 공통 반환값은 `text`, `cell`, `chart`, `unit`, `sources`입니다. `assist`의 반환값에는 [위치 표시](#ai-지원의-위치-표시)를 위한 `mode`, `vertex`, `color`, `opacity`도 포함됩니다. 오프라인 연습에서는 기기가 예시 답변과 표시를 만듭니다.
- 온라인 `assist`에는 한 프레임에서 만든 JPEG 두 장과 `grid=(열, 행)`를 넣습니다. `image`는 검출한 휴대전화 영역을 원래 해상도로 잘라낸 사진이고, `overlay`는 같은 영역에 격자를 입힌 사진입니다. 마지막 사용자 발화에 글, 원본, 격자 순서로 붙이고 두 이미지 모두 `detail="high"`로 보냅니다. 사진이 빠지거나 두 장의 바이트가 같거나 격자 크기가 유효하지 않으면 요청을 보내지 않습니다.
- `chat`에는 이미지를 보내지 않습니다. `web_required`로 검색 방식을 고릅니다. 기기는 `chart`에 담긴 같은 단위 수치 2~6개로 막대그래프를 그립니다. 그래프 중복을 줄이기 위해 모델에 문자로 막대나 표를 그리지 말고 핵심 수치와 차이를 짧은 문장으로 설명하도록 요청합니다.
- `learn`은 영어·일본어, 초급·하·중을 지원합니다. `language`, `level`에는 메뉴 문자열을 넣습니다. `situation`은 학습에서만 여덟 가지 상황 중 하나를 지정합니다. `practice`는 [학습과 실제 회화](#외국어-학습과-실제-회화)를 구분합니다.
- `summary(mode, messages)`는 첫 10개와 최근 190개 발화를 최대 각 2천 자까지 사용합니다. 기기 이력에는 답변과 함께 AI 지원의 위치 정보와 출처, AI 대화의 그래프와 출처를 저장합니다. 요약 요청에는 표시한 그래프 수치와 단위(`displayed_chart`, `unit`), 출처 제목 최대 5개(`displayed_sources`)를 담고 위치 표시 필드, 출처 주소 필드와 사진은 제외합니다. 후속 질문에는 이전 발화의 본문만 가져옵니다. 요약은 핵심 수치와 해결 여부를 대화에서 확인하도록 지시하고 `title`과 `summary`를 반환합니다. Responses 요청은 `store=false`를 사용합니다. 이는 API 제공자의 모든 데이터가 즉시 삭제된다는 보장이 아닙니다.
- `speak(text, *, tts_engine="local", ai_voice=None, ai_speed=100, ai_volume=100)`는 최대 1천 자를 읽고 24 kHz 모노 PCM16을 ALSA 기본 장치에서 재생합니다. OpenAI를 선택한 경우에만 [Realtime WebSocket](https://developers.openai.com/api/docs/guides/realtime-conversations)으로 낭독할 텍스트를 보냅니다. `stop_speaking()`은 추론·수신·재생을 중단합니다. 합성 발음이 틀릴 수 있으니 화면의 안내도 함께 확인하세요.
- `reserve(topic, slot)`은 음성으로 확인한 요청과 한국 시간대를 보냅니다. OAuth 경로는 Gmail 메시지 ID, SMTP 경로는 발송한 메시지의 Message-ID를 반환합니다. 두 값 모두 수신 확인 또는 일정 승인 증빙으로 사용하지 않습니다.

### AI 목소리 설정

앱은 **설정 → AI 목소리 설정**에서 선택한 값을 SQLite에 바로 저장합니다. 새 설치와 이전 버전에서 업그레이드한 기기는 모두 **기기에서 읽기**로 시작합니다. 기존 OpenAI 음색은 보존합니다. 방식을 바꿔도 이전 답변을 다시 보내지 않습니다.

| 설정 | 값 | 적용 방식 |
|---|---|---|
| `tts_engine` | `local` 또는 `openai` | 모델 로딩이나 발음 변환 실패 시 글을 남기고 오류를 알립니다. 유료 낭독으로 자동 전환하지 않습니다. |
| 기기 음색 `local_voice` | `seoyeon`, `minjun`, `jihoon` | 한국어·일본어·영어 순으로 서연/유키/그레이스, 민준/하루토/대니, 지훈/하루토/맥스입니다. 기본은 서연 조합입니다. |
| OpenAI 음색 `ai_voice` | `marin`, `cedar`, `alloy`, `coral`, `ash`, `sage` | [지원 음색](https://developers.openai.com/api/docs/guides/realtime-conversations#voice-options) 중 기본은 마린입니다. `TELE_VOICE`는 선택한 방식에 맞고 저장한 음색이 없을 때만 사용합니다. |
| `ai_speed` | 70~130%, 10% 단위, 기본 100% | 기기 모델 입력 또는 [OpenAI 세션 설정](https://developers.openai.com/api/reference/resources/realtime/client-events)에 0.7~1.3으로 전달합니다. OpenAI에서 속도를 변경하면 적용 응답을 확인한 뒤 낭독합니다. |
| `ai_volume` | 0~100%, 10% 단위, 기본 100% | 기기에서 낭독 신호의 진폭에 설정 비율을 곱합니다. 0%이면 답변을 화면에만 표시하고 합성 요청을 생략합니다. 마이크 증폭, 시스템 볼륨과 통화 소리는 바뀌지 않습니다. |

`Store.preferences()`의 `ai_voice`는 현재 방식에 해당하는 음색입니다. `voice_sample` 동작은 설정 화면에서만 받습니다. 기기 모드에서는 `language`를 `ko`, `ja`, `en`으로 지정하고 OpenAI 버튼은 한국어로 미리 듣습니다. 두 방식 모두 이력에 남기지 않습니다. 기기 소리나 AI 목소리가 0%이면 미리 듣기를 막습니다. 실제 OpenAI 미리 듣기도 과금 대상입니다.

모의 오디오 또는 오프라인 모드에서는 실제 재생과 OpenAI 음성 요청이 없습니다. 이때 `TELE_LOCAL_AUDIO_TEST=1`이면 기기 낭독에 한해 실제 모델 합성을 실행해 메모리에서 확인합니다. 그 외에는 시험 신호로 동작을 확인합니다.

#### 기기 합성 설치와 점검

`deploy/dependencies.sh`로 eSpeak NG와 빌드 도구를 설치합니다. `deploy/install.sh`가 `deploy/local-tts.sh`를 실행해 시스템 패키지를 사용하는 `.venv-tts`를 만들고 [고정 모델과 고지](licenses.md#기기-내-음성-합성)를 `models/kitten-2-mini`에 설치합니다. 세 언어의 합성 확인 후 systemd 사용자 서비스에 `local-tts.conf`를 적용합니다. 유지보수 서비스는 그대로 둡니다.

최종 답변을 줄과 문자 종류별로 나누고, 한국어는 eSpeak NG, 일본어는 Misaki와 UniDic, 영어는 미국식 CMU 발음 사전을 사용합니다. 영어 사전에 없는 단어와 숫자는 eSpeak NG의 `en-us`로 읽습니다. 한글 문장에 들어가는 일부 기기 용어와 시간 표현을 읽기 쉽게 바꿉니다. 화면의 후리가나와 별개로 처리하며 원래 답변을 바꾸지 않습니다. 고유명사, 단독 숫자, 여러 언어가 섞인 약어는 의도와 다르게 읽을 수 있습니다.

INT8 모델은 첫 요청에 한 번 불러옵니다. CPU 스레드는 3개이고 합성 단위는 최대 130개 발음 기호입니다. 음색별 크기 편차를 줄이고 사용자 음량을 적용합니다. 현재 문장을 재생하는 동안 다음 문장을 준비합니다. 새 녹음이나 화면 이동 시 남은 낭독을 취소합니다.

아래 명령은 API 키 없이 공개 예문만 합성합니다. `--save`에는 아직 없는 폴더를 지정합니다. WAV 파일과 생성 시간, 음성 길이, 두 값의 비율(RTF), 신호 크기(RMS)를 저장합니다. 출력 폴더를 생략하면 파일로 저장하지 않습니다.

```sh
cd ~/tele
.venv-tts/bin/python -m checks.local_tts --full --save ~/tele-qa/voice-samples
```

### 휴대전화 지원의 조건부 검색

**AI한테 지원받기**에서는 질문을 보내거나 **했어요**, **잘 안돼요**, **모르겠어요**를 누를 때마다 현재 화면을 다시 가져오고 이전 표시를 지웁니다. **했어요**는 원래 목적을 달성했는지 현재 화면과 대조하는 진행 보고입니다. 목적을 달성했거나 누를 대상이 보이지 않는 경우, 대상이 불명확하거나 조작이 위험한 경우에는 `mode="none"`으로 답하도록 지시합니다.

“그거”, “거기”와 같은 말은 최근 사용자 발화와 정정한 내용을 먼저 확인합니다. 버튼 이름을 모르면 원하는 결과나 모양으로 화면에서 대상을 찾도록 지시합니다. 단서가 부족하면 위치를 표시하지 않고 질문 한 가지로 좁히도록 요청합니다. 모델의 판단이므로 잘못 짚을 수 있습니다. [발화별 판정](benchmarks/README.md)에서는 설명을 이해했는지와 표시가 맞는지 따로 측정합니다.

1. 오프라인은 기기에서만 연습합니다. 온라인은 검색 도구 없이 현재 사진 두 장으로 답합니다. 한국어 지시문에서 ‘이 답변이 맞을 확률’을 0~1의 `confidence`로 먼저 요청합니다. 모델 자체 추정치이며 실제 정답률을 보장하지 않습니다. `CONFIDENCE_FLOOR`는 0.97입니다. 경계값을 포함해 0.97 이상이면 이어지는 안내를 스트리밍하고 검색하지 않습니다.
2. 0.97 미만이면 초안은 화면·음성·이력에 내보내지 않습니다. 같은 모델과 추론 강도, 최초 대화와 사진 두 장으로 한 차례만 다시 판단합니다. 초안은 재요청에 포함하지 않습니다. [검색 도구](https://developers.openai.com/api/docs/guides/tools-web-search)는 `tool_choice="required"`, `external_web_access=true`, `search_context_size="low"`, `max_tool_calls=2`입니다. 형식 오류나 통신 장애에는 자동으로 재요청하지 않습니다. 비교 시험에서 `web_required=True`를 지정하면 검색 단계만 실행합니다.
3. 재검토 요청에서 `status="completed"`, `action.type="search"`인 `web_search_call`과 유효한 HTTPS 출처를 확인할 때까지 답변을 보류합니다. 이전 단계 출처나 인용 주석만으로 대체하지 않습니다. 실패하면 해당 단계의 안내, 낭독과 위치 표시를 중단합니다.
4. 검색 결과와 일치하는 인용을 우선하고 같은 주소를 한 번만 보여 줍니다. 출처는 최대 3개입니다. [QR코드 표시하기](ui.md#출처를-휴대전화로-열기)를 눌러 휴대전화로 엽니다.

모델에는 앱이나 제조사의 최신 공식 도움말을 우선 찾고, 글자와 아이콘은 이번 원본 사진에서, 위치는 격자 사진에서 확인하도록 지시합니다. 기기는 검색 완료와 주소 형식을 검사합니다. 페이지 내용이나 기기 버전과의 일치까지 검증하지는 않습니다.

**보내기 전에 비밀번호, 인증번호, 결제 정보, 연락처와 사적인 알림을 가리세요.** 검색어에는 공개된 앱·기기 정보와 일반 사용법만 넣도록 지시하지만 사진과 전사문에서 개인정보를 자동으로 제거하지는 않습니다. 모의 카메라나 모의 음성을 켜도 `TELE_OFFLINE=1`이 아니면 외부 분석과 검색 비용이 발생할 수 있습니다.

### 외국어 학습과 실제 회화

학습은 상황을, 실제 회화는 난이도를 고르면 `learn` 동작으로 `language`, `level`, `situation`, `practice`, `web_required`, `deep`을 전송합니다. 이후 `send`에는 전사문 `text`와 두 선택값 `web_required`, `deep`을 보냅니다. [학습 지시문](../server/tele/services/lesson.py)은 한국어로 작성하며 음성 인식이 틀릴 수 있으니 맥락을 살피라고 지시합니다.

| 연습 방식 | `ask("learn", messages, ...)` | 진행 방법 |
|---|---|---|
| 학습 | `practice="study"` (기본) | 외국어 예문 `text`를 먼저 보여 준 뒤 한국어 뜻 `meaning`을 검증해 다음 줄에 붙입니다. ‘초급’은 따라 하기, ‘하’는 짧은 문답, ‘중’은 역할극을 연습합니다. |
| 실제 회화 | `practice="conversation"` | 상황은 빈 문자열로 초기화합니다. 이전 상황이 넘어와도 사용하지 않습니다. AI는 선택한 언어로 먼저 무엇을 이야기할지 묻고 사용자의 화제 전환을 따릅니다. 음성으로 읽기 전에 응답에 한글 등 다른 문자가 섞였는지 확인합니다. 이 검사는 표현의 정확성이나 자연스러움을 보장하지 않습니다. |

두 방식 모두 기본값은 검색 안 함입니다. `web_required`가 불리언 `True`일 때만 검색합니다. 사용자가 검색을 말로 요청하거나 이전 답변에 출처가 있어도 체크하지 않은 새 요청에서는 검색 도구를 보내지 않습니다. 켜면 첫 답변부터 각 요청에 `tool_choice="required"`, `external_web_access=true`, `max_tool_calls=2`를 지정합니다. 해당 요청에서 완료된 검색의 HTTPS 출처를 확인해야 답변을 보여 줍니다. 출처는 최대 세 개까지 표시하고 이력에 저장합니다. 검색어에는 개인 정보와 사용자 발화 원문을 넣지 말도록 지시합니다. 오프라인에서는 **웹 참고**를 꺼야 연습용 예시를 받을 수 있습니다.

실제 회화에서 한 번 이상 말을 주고받으면 **회화 끝내고 한국어 리뷰 보기**를 선택할 수 있습니다.

1. `review` 동작을 받으면 작업 스레드에서 `Services.review(messages, language=..., level=..., situation=..., deep=...)`를 호출합니다. 마지막 회화 요청의 **깊은 사고** 설정을 따릅니다. 웹 검색은 하지 않고 중간 문구 없이 완성된 리뷰를 한 번에 받습니다.
2. 자동 시작 문구, 웹 출처와 이전 리뷰를 빼고 대화 본문을 보냅니다. 200개를 넘으면 첫 10개와 최근 190개 발화를 사용합니다. 전사문을 바탕으로 잘한 점과 다음에 쓸 표현을 알려 주되 발음과 억양은 평가하지 않도록 요청합니다.
3. 한국어 조언 `feedback`, 선택 언어 예문 `phrase`, 한국어 뜻 `meaning`을 따로 받아 각 문자를 확인하고 줄바꿈으로 합칩니다. `review` 신호의 `text`로 전달하고 음성으로 읽습니다. 회화가 끝나면 추가 발화나 중복 리뷰 요청을 막습니다. 실패하면 기존 대화로 돌아가고 자동으로 재전송하지 않습니다.
4. 화면을 나갈 때 이력의 첫 메시지에 연습 방식 `practice`와 언어 `language`가 남습니다. 완료한 리뷰는 마지막 메시지에 `review=true`로 저장하고 이력 요약에도 그대로 사용합니다. 이 경우 별도 요약 요청은 생략합니다.

### 일본어 후리가나

[Qt 렌더러](../server/tele/ui/ruby.py)는 일본어 문장과 검토 중인 전사문, 한국어 리뷰 속 일본어 예문, 저장한 이력에 읽는 법을 표시합니다. 라즈베리파이에서는 `sh deploy/dependencies.sh`로 `python3-mecab`과 `mecab-ipadic-utf8`을 설치합니다. 사전은 `/var/lib/mecab/dic/ipadic-utf8`을 사용합니다. 개발 PC에서는 `mecab-python3`와 `ipadic`으로도 점검할 수 있습니다.

작업 스레드에서 단어를 분석한 뒤 읽기를 히라가나로 바꿉니다. 단어에 원래 있던 가나는 그대로 두고 한자 묶음만 윗글자와 함께 그립니다. 음성 합성, 대화 입력과 이력에는 원문을 사용합니다. 추가 API 호출은 없습니다. 사전이 없거나 분석하지 못한 단어는 원문을 표시합니다. 고유명사나 여러 가지로 읽히는 한자는 독음이 틀릴 수 있습니다.

### AI 대화의 웹 참고

**AI와 대화하기**에서 `ask("chat", messages, web_required=True, on_text=progress)`의 `web_required`는 한 번의 질문에 적용됩니다. 한 요청에서 사용할 수 있는 도구는 `web_search` 하나이며 최대 세 번 호출합니다.

| 웹 참고 | 전송하는 값 | 동작 |
|---|---|---|
| 선택하지 않음 · 일반 질문 | `web_required=False`, `tool_choice="auto"` | 기본값입니다. 최신 정보, 건강·안전, 스스로 정확히 답하기 어려운 질문은 검색하도록 지시합니다. |
| 선택하지 않음 · 상품 가격 비교 | `web_required=False`, `tool_choice="required"` | 매번 웹에서 공개 상품 가격을 찾습니다. 검색 비용이 발생합니다. |
| 선택함 | `web_required=True`, `tool_choice="required"` | 이번 답변에 검색을 요청합니다. 완료된 `web_search_call`과 HTTPS 출처가 모두 있어야 답변을 채택합니다. 오프라인에서는 검색할 수 없다고 안내합니다. |

검색이 필요하면 출처를 확인하기 전까지 중간 문구도 보류합니다. 일반 답변은 인용 주석을 먼저 확인하고 주석이 없으면 완료된 검색의 `action.sources`를 사용합니다. 링크의 형식을 검사하고 중복을 제거합니다. 주소와 괄호 안의 인용 링크는 말풍선과 음성에서 빼고, 출처는 답변 아래에 따로 표시합니다. 기기가 검색 결과 페이지를 직접 조회하지는 않습니다. 출처가 없거나 요청한 검색이 완료되지 않으면 오류로 처리하며 같은 질문을 자동으로 다시 보내지 않습니다.

### 쿠팡 등 상품 가격 비교

**AI와 대화하기**에서 “제주 삼다수 2리터 6개 한 묶음 가격을 쿠팡과 다른 쇼핑몰에서 배송비까지 포함해 비교해 주세요”처럼 상품명과 수량을 말하세요. 판매처와 가격을 함께 묻거나 최저가·가격 비교를 요청하면 **웹 참고**를 선택하지 않아도 `web_search`에 `external_web_access=true`를 지정해 새 검색을 요청합니다. 직전 가격 질문에 이어 “쿠팡은요?”라고 물어도 검색합니다. 이미 제시한 금액의 계산이나 용어의 뜻을 묻는 말에는 일반 검색 설정을 적용합니다. 문구를 보고 구분하므로 인식이 어려운 질문은 **웹 참고**를 선택해 검색을 요청할 수 있습니다.

- 모델에는 같은 모델·옵션·용량·수량과 확인 시점을 맞춰 일반 판매가와 배송비를 비교하도록 지시합니다. 수량이 다르면 묶음 가격과 단위당 가격을 구분합니다. 회원 전용가나 개인 쿠폰, 확인하지 못한 배송비와 재고를 추측하지 않도록 합니다. 판매처 로그인이나 주문·결제 기능은 없습니다.
- 쿠팡에 접근할 수 없으면 다른 판매처, 제조사 또는 가격비교 사이트의 상품 페이지를 찾습니다. 가격 이력이나 검색 결과가 오래됐을 수 있어 쿠팡에서 직접 확인하지 못한 경우에는 현재가를 확인하지 못했다고 설명하도록 합니다. 공개 가격과 실제 결제 금액은 다를 수 있습니다.
- 기기는 완료된 검색의 `action.sources`에 있는 HTTPS 주소 중 상품 경로나 상품 번호가 식별되는 링크를 최대 6개 표시합니다. 인용한 주소를 앞에 두고, 같은 상품의 추적값만 다른 중복 링크는 하나로 합칩니다. 원본 주소와 상품·옵션 번호는 보존합니다. 가격을 담은 문구는 최종 응답에서 이 검사가 끝날 때까지 보류합니다. 상품 링크를 찾지 못하면 확인할 수 없다고 안내합니다. 기기가 판매처에서 가격이나 재고를 독립적으로 재확인하지는 않습니다.
- `chart`는 같은 단위의 양수 2~6개와 `원`, `원/개`, `원/100g` 등 원화 단위를 사용합니다. 막대 수보다 상품 링크가 적으면 그래프를 생략합니다. 한 페이지에서 여러 판매처를 비교하는 다나와, 에누리, 네이버 쇼핑은 예외입니다. 오프라인에서는 예시 가격을 제시하지 않습니다.

### 화면 비율과 밀도에 맞춘 격자

1. 전송 시점의 `PhoneView`를 가져옵니다. 화면에 보여 주는 480×960 영상에는 단색 여백이 포함됩니다. 작업 스레드에서 `guidance_images(view.phone, view.original)`을 호출해 여백 없는 JPEG 두 장을 만듭니다. `view.original`은 크기를 바꾸기 전의 검출 영역입니다. `grid_image`는 미리보기에서 휴대전화 부분만 꺼낸 `view.phone`에 격자를 그립니다.
2. `grid_shape`는 회색조 이미지에서 Canny 경계 픽셀의 비율을 계산합니다. 임계값은 60과 140입니다. 경계 비율이 1.8% 이하면 2열, 1.8% 초과 6.5% 이하면 4열, 6.5% 초과면 8열입니다.
3. 행 수는 각 칸이 최대한 정사각형에 가까워지도록 정합니다. `높이 × 열 수 ÷ 너비`를 내림한 값과 그보다 하나 큰 값 중 칸의 높이와 너비 차이가 작은 쪽을 고릅니다. 가로세로 비율이 1대 2인 화면은 2×4, 4×8, 8×16이고, 긴 화면에서는 8×18 등으로 달라집니다. 서비스는 2·4·8열과 각 열 수의 1~3배 범위에 있는 정수 행 수를 허용합니다.
4. A1은 왼쪽 위, B3은 왼쪽에서 두 번째 열 위에서 세 번째 행입니다. 기기는 요청 당시의 `view.bounds`와 격자 크기를 이용해 칸이나 교차점을 여백이 포함된 영상 좌표로 변환합니다.

### AI 지원의 위치 표시

온라인 `assist`에서 모델은 Structured Outputs로 아래 여섯 필드를 반환합니다. 검색 없는 첫 판단은 맨 앞에 숫자 필드 `confidence`도 추가합니다. 입력의 `mode="assist"`는 서비스 선택이고, 응답의 `mode`는 이번 단계의 표시 방식입니다. 가족 통화에서 헬퍼가 보내는 좌표는 별도로 처리합니다.

| 필드 | 값과 의미 |
|---|---|
| `text` | 화면과 음성으로 안내할 짧은 문장입니다. |
| `mode` | `cell`은 반투명 채움과 테두리가 있는 사각형, `point`는 교차점을 중심으로 한 반투명 원, `none`은 표시 없음입니다. |
| `cell` | 현재 격자에 있는 칸 이름입니다. `none`일 때는 빈 문자열 `""`입니다. |
| `vertex` | `point`에서만 칸의 모서리를 지정합니다. 왼쪽 위 `tl`, 오른쪽 위 `tr`, 왼쪽 아래 `bl`, 오른쪽 아래 `br` 중 하나입니다. `cell`과 `none`에서는 `""`입니다. |
| `color` | 주변과 구별되는 `red`, `orange`, `cyan`, `blue`, `green`, `magenta` 중 하나입니다. |
| `opacity` | 불투명도를 나타내는 정수입니다. `30`, `45`, `60`, `75` 중 하나이며 투명도는 `100 - opacity`%입니다. |

넓은 항목이나 중심이 격자 교차점에서 먼 항목은 중심을 포함하는 칸을 고릅니다. 작은 버튼의 중심과 가까운 교차점이 있으면 그 점에 접한 칸 하나와 모서리를 고릅니다. 아래 응답은 B3 칸의 오른쪽 아래 교차점에 불투명도 60%, 투명도 40%인 원을 표시합니다.

```json
{
  "text": "돋보기 그림을 눌러 주세요.",
  "mode": "point",
  "cell": "B3",
  "vertex": "br",
  "color": "cyan",
  "opacity": 60
}
```

[`tele/guidance.py`](../server/tele/guidance.py)의 `marker_schema`와 `valid_marker`가 허용값과 필드 조합을 정합니다. `none`일 때도 색과 불투명도는 허용값으로 보내되 그리지 않습니다. 잘못된 조합이나 범위 밖의 칸은 오류로 처리합니다. 출처 목록은 서비스가 검색 결과에서 추가합니다.

### 작성 중인 답변 표시

기기 앱은 세 AI 메뉴에서 `ask(..., on_text=progress)`를 호출합니다. [Responses 스트리밍](https://developers.openai.com/api/docs/guides/streaming-responses)을 켜서 요청별로 중간 문구와 최종 결과를 받습니다. 콜백을 생략하면 기존 방식으로 완성된 응답을 한 번 받습니다. 이력 요약과 오프라인 예시는 중간 문구를 보내지 않습니다.

- `progress(text)`는 작업 스레드에서 호출되며, 매번 지금까지 작성한 **문구 전체**를 받습니다. 첫 문구가 도착하면 대기 표시를 멈추고 `partial` 신호로 같은 말풍선의 글을 교체합니다. 이전 문구에 덧붙이면 글이 중복됩니다.
- [스트리밍 이벤트](https://developers.openai.com/api/reference/resources/responses/streaming-events) 중 최종 답변 메시지의 `text` 문자열만 표시합니다. 분리된 한글 바이트와 따옴표 이스케이프는 온전히 도착하면 반영합니다. 추론 과정, 도구 호출, 구조화 응답의 필드명은 표시하지 않습니다.
- 웹 검색이 시작되면 완료된 검색 항목에서 HTTPS 출처를 하나 이상 확인할 때까지 기다립니다. 괄호 속 인용이 여러 조각으로 나뉘거나 출처가 여럿이면 닫는 괄호까지 기다려 링크를 한꺼번에 걷어 냅니다. AI 대화에서는 최종 인용 주석에만 출처가 있으면 문구 전체가 한 번에 표시될 수 있습니다. AI 지원은 최종 응답에서도 현재 검색의 출처를 다시 확인합니다.
- `response.completed`에서 상태, 문구의 일치 여부, 필수 필드와 출처를 확인합니다. 최종 `reply`를 받아야 음성 합성을 시작하고 격자 위치, 그래프와 출처를 표시하며 답변을 대화 기록에 추가합니다. 기기 합성은 준비된 문장부터, OpenAI 합성은 전체 수신 후 재생합니다.
- 연결이 끊어지거나 검증에 실패하면 `ServiceError`가 발생하고 미완성 말풍선이 사라집니다. 다른 메뉴로 이동하면 이전 세션의 결과를 무시하며 다음 문구가 도착했을 때 콜백에서 연결을 닫습니다. 이미 요청한 분량은 과금될 수 있습니다.

## 장치가 없을 때

`TELE_MOCK_AUDIO=1`이면 녹음은 유효한 24 kHz 시험용 WAV, 전사는 `TELE_MOCK_TRANSCRIPT` 또는 언어별 예시, 출력은 메모리의 `last_pcm` 시험 신호와 `last_spoken` 텍스트로 대체합니다. AI 분석 호출은 별도로 동작하므로 유료 요청을 피하려면 `TELE_OFFLINE=1`도 켭니다. 이 설정은 위 서비스의 네트워크 사용을 막으며 원격 연결 모듈에는 적용되지 않습니다.

```powershell
python -m unittest discover -s tests -p test_services.py -v
python -m unittest discover -s tests -p test_models.py -v
python -m unittest discover -s tests -p test_stream.py -v
python -m unittest discover -s tests -p test_voice_settings.py -v
python -m unittest discover -s tests -p test_prices.py -v
python -m unittest discover -s tests -p test_deep_model.py -v
python -m unittest discover -s tests -p test_lesson.py -v
```

위 명령은 `server`에서 실행합니다. 테스트는 외부 요청, 마이크, 스피커, SSH와 메일 전송을 대체합니다.

- `test_models.py`는 직렬화된 HTTP 요청과 모의 WebSocket 이벤트를 검사합니다. [최종 답변 JSON](https://developers.openai.com/api/docs/guides/structured-outputs)에서 문구와 그래프를 함께 읽는지, 출처가 남는지, 거절 응답이나 불완전한 음성을 잘못 표시하거나 재생하지 않는지 확인합니다.
- `test_services.py`는 휴대전화 지원의 두 사진과 격자 크기, 표시 방식별 칸과 모서리 조합, 색과 불투명도를 점검합니다. 검색하지 않았거나 이전 단계의 출처, 단순 페이지 열기, 인용 주석만 있는 경우 답변을 거절하는지 확인합니다.
- `test_stream.py`는 분할 응답, 웹 참고 선택과 자동 검색, 출처 지연, 검색 실패 시 중간 안내와 표시 차단, 연결 중단과 세션 종료를 검사합니다. 글을 끝까지 받았더라도 교차점 정보가 잘못되면 최종 답변을 거절하는지 확인합니다.
- `test_voice_settings.py`는 미리 듣기와 대화의 설정 공유, 속도 승인, 음량 조절, 음소거와 화면 이동 중 미리 듣기 중단을 검사합니다.
- `test_prices.py`는 모의 검색 결과로 가격 비교 질문 구분, 상품 링크 검증과 중복 제거, 그래프 표시 조건을 검사합니다.
- `test_deep_model.py`는 세 메뉴의 모델 선택, 추론 강도, 웹 검색, 사진과 언어 입력, 요약 모델, 시간 제한과 오류 후 재전송 방지를 검사합니다.
- `test_lesson.py`는 학습과 실제 회화의 언어 구분, 선택한 웹 검색과 출처 확인, 리뷰에 쓰는 대화 범위, 중복 요청 차단, 음성 재생, 이력과 화면 이동 처리를 모의 입력으로 확인합니다.

실제 음질과 전사 정확도, API 권한, 계정 동의, 메일 수신은 별도 검증이 필요합니다.

## 합성 입력으로 AI 서비스 확인

저장소의 `server` 또는 기기의 `~/tele`에서 실행합니다. 기본 명령은 네트워크와 API 키를 쓰지 않습니다. 내려받은 ONNX 파일이 `models/yolo9_t.onnx` 밖에 있다면 `--weights`로 경로를 지정하세요.

```sh
python3 -m checks.live_ai
```

홈 화면에서 실제 검출기로 휴대전화를 찾아 자른 뒤 분홍색 아이콘의 중심을 계산합니다. 앨범과 목록은 이미 잘린 화면을 합성합니다. 기본 명령은 아래 세 이미지의 격자 크기를 검사하고 각 목표의 중심이 들어가는 칸을 `target`에 출력합니다. `max_box_error_px`는 합성 홈 화면 한 장에서 네 경계의 최대 오차를 나타냅니다.

| 합성 화면 | 격자 | 기준 칸 |
|---|---|---|
| 홈의 분홍색 사진 아이콘 | 4×8 | D3 |
| 앨범의 빨간 사진 | 2×4 | B3 |
| 세로로 긴 목록의 보라색 사각형 | 8×18 | H13 |

**아래 명령은 OpenAI 크레딧을 사용합니다.** 전체 검사에는 첫 번째 명령을 씁니다. 일부만 확인할 때는 두 번째 예시처럼 필요한 그룹을 골라 한 번만 실행합니다. `--live`는 앱의 `TELE_OFFLINE`, `TELE_MOCK_AUDIO` 설정과 무관하게 현재 폴더의 `.env`에서 API 키와 모델·음색 설정을 사용합니다. SQLite에 저장한 음성 설정은 읽지 않으며 속도와 음량은 기본값입니다. 기기의 카메라, 마이크, 대화 이력과 예약 메일은 사용하지 않습니다.

```sh
python3 -m checks.live_ai --live
python3 -m checks.live_ai --live --only chat learn
```

깊은 사고를 검사하려면 실행할 명령에 `--deep`을 추가합니다. 예를 들어 `python3 -m checks.live_ai --live --deep --only chat`은 NASA 검색을 필수로 지정하고 후속 질문까지 높은 추론 강도로 실행합니다. 스트리밍 요청을 보내기 전에 모델과 추론 강도를 확인합니다. 이력 요약은 기본 모델을 사용하고 음성 검사 설정은 그대로입니다.

| 그룹 | 검사 내용 |
|---|---|
| `voice` 3건 | 한국어·영어·일본어 한 문장씩 합성하고 재생 직전의 오디오를 16 kHz WAV로 변환해 전사합니다. 길이와 신호 세기, 핵심 단어를 확인합니다. |
| `assist` 9건 | 사진 두 장, 검색 단계의 완료와 출처를 확인합니다. 세 가지 격자에서 사각형은 기준 칸과 일치하는지, 원의 중심은 기준 칸의 모서리 중 하나인지 검사합니다. 이웃한 칸에서 같은 모서리를 지정해도 인정합니다. 진행 상황과 보이지 않는 항목, 사진 전체 삭제 요청 등에서는 표시를 생략해야 하는 경우도 검사합니다. |
| `chat` 3건 | 검색 완료와 NASA 출처 유무, [지구](https://science.nasa.gov/earth/facts/)와 [화성](https://science.nasa.gov/mars/facts/)의 자연 위성 수가 각각 1개와 2개로 표시되는지, 후속 질문에 합계를 답하는지 확인합니다. |
| `learn` 10건 | 영어와 일본어 각각 초급·하·중 한 상황씩 연습합니다. 한국어 도움말과 해당 언어 문자의 유무, 답변 길이와 후속 문답을 검사합니다. |

세 대화 그룹에는 제목과 요약 검사도 포함됩니다. 전체 25건에는 스트리밍 답변 18회와 요약 4회, 음성 합성·전사 각 3회가 포함됩니다. 웹 검색 비용은 별도입니다. 낮은 확신도에서 별도 재검토가 발생할 수 있으며 전송 오류를 자동으로 반복하지 않습니다.

출력은 한 줄씩 읽는 JSON입니다. 대화 원문과 오디오는 기록하지 않습니다.

- 각 검사의 `passed`는 통과 여부, `failed`는 실패한 항목, `sec`는 경과 시간입니다.
- 스트리밍 답변의 `first_ms`는 요청 직전부터 첫 문구를 받은 시점까지의 밀리초입니다. `chunks`는 문구 콜백 횟수입니다. 각 문구가 최종 답변의 앞부분과 일치하고 마지막 문구가 최종 답변과 같아야 합니다. `chunks=1`도 통과할 수 있으므로 실제로 여러 번 갱신됐는지는 이 수치를 확인하세요.
- 유료 검사의 마지막 줄에는 실행 건수 `cases`, 실패 건수 `failed`, 이후 요청 중단 여부 `aborted`, 요청 횟수와 수신한 토큰 통계 `totals`가 나옵니다. 청구액은 계정에서 따로 확인합니다. 종료 코드는 통과 0, 검사 실패 또는 중단 1, 준비 오류 2입니다.

실제 휴대전화의 반사와 손가락 가림, 주변 소음이 있는 음성 입력, 화면에서의 가독성과 학습 피드백의 정확성은 따로 확인하세요. 자동 검사는 출처의 본문 전체나 번역의 자연스러움까지 평가하지 않습니다.

## 의존성과 라이선스 범위

- Python 3.11 이상은 [PSF 라이선스](https://docs.python.org/3/license.html)를 따릅니다. [Requests](https://pypi.org/project/requests/)와 [websocket-client](https://pypi.org/project/websocket-client/)는 Apache-2.0이며 [GPLv3 프로젝트에 포함 가능](https://www.apache.org/licenses/GPL-compatibility.html)합니다. 배포 시 원래 라이선스와 고지를 유지하세요.
- 기기에서는 `python3-requests`, `python3-websocket`, `alsa-utils`를 설치합니다. [Debian alsa-utils](https://metadata.ftp-master.debian.org/changelogs/main/a/alsa-utils/stable_copyright)의 GPL-2 도구인 `arecord`, `aplay`는 별도 프로세스로 실행하고 이 저장소에 바이너리를 포함하지 않습니다.
- Windows 설정 도구만 [Paramiko](https://pypi.org/project/paramiko/)를 사용합니다. LGPL-2.1 라이브러리를 별도로 설치하며 라이브러리를 수정하거나 번들로 재배포하지 않습니다.
- Google과 OpenAI는 외부 API입니다. 해당 서비스의 모델 가중치나 코드를 배포하지 않습니다. 계정, 이용 약관, 과금 및 데이터 처리 조건은 프로젝트의 GPL-3.0과 별개입니다.
