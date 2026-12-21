# Tele Helper 1.1.0

[English](README.md) · [제품 소개](https://jeongwoo-gobroad.github.io/Tele-Helper/) · [헬퍼 로그인](https://tele-helper.xoild.chatgpt.site/) · [3D 조립도](https://tele-advisor.xoild.chatgpt.site/)

부모님이 스마트폰을 뒤쪽 거치대에 올리면 앞쪽 터치 화면에 휴대전화가 보입니다. 가족이나 AI가 누를 곳을 표시합니다. 부모님은 옆으로 손을 넣어 실제 휴대전화를 누릅니다. 스마트폰에 원격 조작 앱을 설치할 필요가 없습니다.

<img alt="Tele-Advisor Astra 탁상형 기기의 조립 렌더링" src="docs/assets/astra.png" width="650">

## 처음 사용하기

1. 부모님이 **정우한테 지원받기**를 열고 **동의하고 연결하기**를 누릅니다.
2. 가족은 PC 또는 Mac에서 [헬퍼 웹](https://tele-helper.xoild.chatgpt.site/)에 로그인한 뒤 **연결하기**를 누릅니다. 통화하려면 브라우저에 마이크 사용을 허용합니다.
3. 화면을 가리키거나 **칸 표시**를 고릅니다. 휴대전화 여백을 제외하고 화면 복잡도에 따라 가로 2·4·8칸을 자동으로 고릅니다. 세로 칸 수는 각 칸이 정사각형에 가장 가까워지도록 맞춥니다. 가로 칸 수는 직접 바꿀 수 있습니다. 메모를 보내면 기기 아래쪽에 표시됩니다. 공유 중에는 비밀번호, 인증번호, 결제 정보를 보이지 않도록 합니다.
4. 부모님이 **홈**이나 **공유 끝내기**를 누르면 공유가 끝납니다. 상대가 끊으면 다시 동의해야 새 연결을 받을 수 있습니다.

헬퍼 웹은 가족 계정으로 보호됩니다. 이 저장소를 복제하면 직접 운영할 웹과 계정을 설정해야 합니다. 직접 연결이 어려울 때는 헬퍼의 **직접 연결이 안 될 때**에서 신뢰하는 TURN 서버의 임시 JSON 파일을 열 수 있습니다. 암호화된 통화가 해당 서버를 거치며 서버가 접속 정보를 볼 수 있습니다. 인증 정보는 헬퍼 브라우저에서만 사용합니다. [연결 방식과 설정](client/README.md)

## 기능

|화면|할 수 있는 일|
|---|---|
|가족 지원|양방향 음성, 휴대전화 영상, 포인팅과 메모, 대화 전사와 요약|
|지원 예약|도움받을 내용을 말하고 한국 시간으로 날짜와 30분 단위 시각을 선택해 Gmail로 요청|
|AI 지원|음성 전사문과 격자를 입힌 휴대전화 사진으로 한 단계씩 안내. 진행 상황을 버튼으로 전달|
|AI 대화|웹 참고 선택 및 자동 검색, 쇼핑 가격 비교, 막대그래프와 접이식 QR 출처|
|외국어 학습|국기와 언어, 학습 상황을 구분해 표시. 영어·일본어, 초급·하·중, 여덟 가지 상황|
|이력·설정·종료|기기에 저장된 주제와 해결 과정, 라이트·다크·대구 일출/일몰 자동 전환, 유휴 밝기, 글자 크기·소리·마이크 조절, 확인 후 전원 종료|

AI에 질문을 보내면 대기 점이 움직이고 같은 말풍선에 답이 조금씩 나타납니다. 답이 완성되면 음성으로 읽어 줍니다. 미사용 시 화면 밝기를 낮추는 시간은 기본 5분이며 1~120분 또는 끄기(0분)로 조절합니다. 어두워진 화면을 처음 누르면 밝기만 돌아옵니다.

**깊은 사고**는 AI 지원·대화·외국어 학습에서 선택할 수 있습니다. 기본은 GPT‑6 Luna이며, 선택하면 GPT‑6.2 Sol이 높은 추론 강도로 답합니다. 응답이 늦어지거나 비용이 더 들 수 있습니다. 같은 단계에서 **잘 안돼요**를 연속 두 번 누르면 다음 답변부터 전환할지 물어봅니다. 설정에서 1~10회로 조절하거나 0으로 제안만 끌 수 있습니다. 새 대화는 기본 모델로 시작합니다.

**웹 참고**를 누르면 출처가 확인된 검색 결과를 사용합니다. 끄면 AI가 질문에 따라 검색 여부를 고릅니다. 쿠팡 등 쇼핑 가격 비교는 웹에서 같은 상품과 수량을 확인합니다. 상품 출처를 확인한 뒤 가격을 표시합니다. 회원가와 배송비는 조건에 따라 달라지므로 휴대전화에서 최종 금액을 확인하세요. 대화와 이력에서 출처를 펼치면 QR코드로 원문을 볼 수 있습니다.

**설정 → AI 목소리 설정**에서 여섯 가지 목소리를 선택하고 말하는 속도(70~130%)와 AI 음량(0~100%)을 기기 소리와 별도로 조절할 수 있습니다. 소리를 들으려면 오디오 장치를 연결하고 모의 음성을 해제해야 합니다.

**소유자 유지보수**는 [등록한 PC 또는 Mac](client/maintenance/README.md)에서 기기가 켜져 있고 인터넷에 연결된 동안 사용할 수 있습니다. 통화나 화면 공유를 시작할 필요가 없습니다. 헬퍼의 SSH 메뉴에서 최대 3분간 유효한 일회용 터널 비밀번호를 발급받고, 표시된 명령을 실행한 뒤 기존 SSH 계정으로 인증합니다.

[화면별 사용법](docs/ui.md) · [모델·Gmail 설정](docs/services.md) · [하드웨어와 촬영 범위](docs/hardware.md) · [검증 범위](docs/verification.md)

## 라즈베리파이에 설치

Raspberry Pi OS 64비트 Trixie, Wayland 데스크톱 자동 로그인, 세로 720×1280 화면을 기준으로 합니다. Pi의 작업 폴더는 `~/tele`입니다. 기존 `.env`와 이력이 있는 경우 그대로 유지합니다.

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

- 설치 스크립트는 MIT로 표시된 [LibreYOLO YOLO9 Tiny](https://huggingface.co/LibreYOLO/libreyolo-web)를 고정된 버전에서 내려받고 SHA-256을 확인합니다. OpenCV DNN이 Pi에서 실행합니다. 가중치는 저장소에 포함하지 않습니다.
- `~/.config/autostart/tele-helper.desktop`이 그래픽 세션 로그인 후 사용자 서비스 `tele-helper.service`를 시작합니다. 독립적으로 `enable`할 필요가 없습니다. `systemctl --user status tele-helper`로 확인합니다. 디스플레이 기본 방향은 [하드웨어 안내](docs/hardware.md)에 맞춥니다.
- 터치 화면에서 시스템을 종료하려면 `sudo sh deploy/poweroff.sh`를 실행합니다. 현재 사용자의 `/usr/bin/systemctl poweroff` 한 명령만 암호 입력 없이 실행하도록 설정합니다. 권한은 `/etc/sudoers.d/tele-helper-poweroff`에 있습니다.
- 설치 예제는 모의 카메라·음성, 오프라인 AI 응답으로 시작합니다. 실제 서비스는 `~/tele/.env`에 `OPENAI_API_KEY`, `TELE_SITE`, `TELE_DEVICE_TOKEN`을 설정하고 `TELE_OFFLINE=0`으로 전환합니다. 실제 장치를 연결한 후 `TELE_MOCK_CAMERA=0`, `TELE_MOCK_AUDIO=0`을 각각 적용합니다. 변경한 뒤 `systemctl --user restart tele-helper`를 실행합니다.
- [Gmail 연결](docs/services.md)을 마쳐야 예약 메일을 보낼 수 있습니다. 모의 음성이나 오프라인 상태에서는 발송을 차단합니다. 발송 성공 후에도 상대의 회신이 필요합니다.

## 데이터와 테스트

카메라 전체 영상은 Pi에서 처리합니다. 가족 지원에서는 잘라낸 영상과 통화 음성, 표시와 메모를 WebRTC로 주고받습니다. Sites는 로그인과 최초 연결 정보 교환에 사용합니다. 실제 음성 전사, AI 도움말, 웹 검색과 요약은 외부 OpenAI API를 사용하며 비용이 발생할 수 있습니다. AI 지원은 질문과 진행 버튼을 보낼 때만 격자 사진을 첨부합니다.

녹음과 원본 영상은 이력에 저장하지 않습니다. 대화문과 메모, 요약, 설정은 `~/tele/state/sessions.sqlite3`에 보관하며 자동 삭제 기한은 없습니다. 이 파일은 암호화하지 않으므로 기기 계정 접근을 보호하세요.

```sh
cd ~/tele
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

서버 소스는 [server](server/), 헬퍼 소스는 [client](client/), GitHub Pages는 [docs](docs/)에 있습니다. [개발 규칙](AGENTS.md) · [GPL-3.0](LICENSE) · [라이선스 검토와 제3자 고지](docs/licenses.md)
