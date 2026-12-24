# Tele-Advisor Astra와 Tele-Helper

[3D 조립도와 출력 파일](https://tele-advisor.xoild.chatgpt.site/) · [한국어 안내](../README.ko.md) · [English](../README.md) · [Camera setup in English](#camera-setup)

앞쪽의 세로 화면은 안내를 보는 곳이고 뒤쪽의 휴대전화는 손으로 직접 누르는 곳입니다. 두 화면은 같은 방향을 향합니다. 앞쪽 본체 뒷면에 달린 카메라가 휴대전화를 향해 촬영합니다.

![Tele-Advisor Astra 조립 렌더링. 두 화면에는 예시 그림이 표시됩니다.](assets/astra.png)

## 설계 기준

| 항목 | Tele-Advisor Astra 설계값 |
| --- | --- |
| 보드 | Raspberry Pi 5 |
| 앞쪽 화면 | Touch Display 2, 7인치, 세로 720 × 1280, 유효 영역 86.94 × 154.56 mm |
| 카메라 | Camera Module 3 Standard, 기판 25 mm 변을 세로로 고정 |
| 화면 기울기 | 책상 기준 65° |
| 조립 외형 | 너비 156 × 깊이 363 × 높이 264.94 mm |
| 기준 휴대전화 | 케이스 포함 83 × 168 × 12 mm, 공칭 간격 84 mm 클립 4개 |
| 출력 | 200 × 200 mm 출력판, 기본 부품 11종 16개, 가장 긴 변 195.6 mm |

원본의 `checks.json`에 기록된 렌즈 앞끝과 화면의 거리, 예상 촬영 범위는 아래와 같습니다. 뒷면 패드 0.5 mm와 세로 배치한 일반각 카메라의 공칭 화각 41° × 66°를 가정했습니다. 현재 카메라 모드의 실제 화각과 초점은 조립 후 확인해야 합니다.

| 케이스 포함 두께 | 거리 | 예상 촬영 폭 × 높이 |
| --- | --- | --- |
| 8 mm | 167.57 mm | 125.30 × 217.64 mm |
| 12 mm | 163.57 mm | 122.31 × 212.45 mm |
| 16 mm | 159.57 mm | 119.32 × 207.25 mm |

## 실제 장치에 맞추기

1. 양쪽 클립이 버튼을 누르지 않게 휴대전화를 놓습니다. 잠금번호나 알림이 없는 시험 화면을 사용합니다.
2. 휴대전화에 표시한 문자가 똑바로 보이는지 확인합니다. 기본 카메라 회전값은 `TELE_ROTATION=90`입니다. 상하가 뒤집혀 있다면 `270`으로 조정합니다. 터치 화면의 OS 방향과 카메라 회전은 각각 설정합니다.
3. 확대 전 네 모서리와 화면 가장자리의 작은 글씨를 확인합니다. 실물 폰의 카메라 돌출부, 반사, 주변 조명, 자동 초점에 따라 보이는 영역이 달라집니다.
4. 중앙과 네 모서리를 한 곳씩 가리켜 PC에 표시한 곳과 기기에 보이는 곳이 일치하는지 확인합니다. 손이 화면을 가릴 때, 휴대폰을 꺼낼 때, 연결을 끝낼 때도 확인합니다.

## 와이파이 설치 점검

Pi의 무선 장치를 NetworkManager가 관리해야 [설정 → 와이파이](ui.md#와이파이-연결하기)에서 네트워크를 바꿀 수 있습니다. 앱은 `python3-gi`의 Gio를 통해 시스템 D-Bus에 연결합니다. 기기의 데스크톱에 로그인한 계정으로 아래 항목을 확인하세요.

```sh
systemctl is-active NetworkManager
nmcli radio wifi
nmcli -f DEVICE,TYPE,STATE device status
nmcli general permissions
```

무선 장치가 보이는지, 와이파이가 켜져 있는지, 해당 계정에 주변 검색과 연결 변경 및 저장 권한이 있는지 살펴보세요. 앱에 관리자 권한을 부여할 필요는 없습니다. 원격으로 와이파이를 바꾸면 기존 연결이 끊길 수 있습니다. 기기 앞에서 직접 다시 연결하거나 별도의 유선 연결을 사용할 수 있을 때 바꾸세요.

목록에는 이름을 표시할 수 있는 UTF-8 무선망이 나옵니다. WPA2·WPA3 개인 네트워크와 암호가 없는 네트워크에 연결할 수 있습니다. WPA2와 WPA2·WPA3 혼합망의 비밀번호는 영문, 숫자, 공백과 기호를 조합한 8~63자 또는 16진수 64자입니다. 숨긴 네트워크, WEP, 기관용 인증서나 별도 계정이 필요한 무선망은 앱에서 지원하지 않습니다. 공용망의 웹 로그인 화면도 열리지 않습니다.

[연결 코드](../server/tele/wifi.py)는 목록을 갱신할 때 다른 와이파이로 바꾸지 않습니다. 새 연결 정보는 임시로 적용하고, 연결이 성립하면 NetworkManager에 저장합니다. 비밀번호가 없는 와이파이를 새로 저장하면 자동 연결을 끕니다. 연결을 바꾸다 실패하면 직전에 쓰던 무선망으로 복귀를 시도합니다. 상단의 신호 표시는 공유기와의 연결을 기준으로 하므로 인터넷에 접근할 수 있는지는 따로 점검하세요.

[앱의 자동 연결](ui.md#다음에-켤-때-자동으로-연결하기)은 마지막에 선택한 보안 무선망 한 곳의 이름과 보안 방식을 확인합니다. 앱 시작 시 두 항목이 모두 일치하는 무선망을 찾으면 현재 무선망보다 우선합니다. 저장된 프로필을 재사용할 때는 NetworkManager가 가지고 있는 비밀번호를 앱으로 가져오지 않습니다. 화면 자판으로 비밀번호를 직접 입력하고 연결에 성공한 경우에는 앱도 비밀번호를 암호화해 보관합니다.

부팅 직후 무선 장치가 준비되지 않았거나 원하는 망이 보이지 않으면 2초 간격을 두고 최대 세 번 확인합니다. 사용자가 와이파이를 꺼 둔 경우에는 켜지 않습니다. 한 번도 연결에 성공하지 않은 보안 프로필은 목록에서 비밀번호 입력이 필요한 것으로 표시합니다.

앱의 연결 기록은 `~/tele/state/wifi.enc`에 두고 암호화 키는 `~/.config/tele-helper/wifi.key`에 따로 둡니다. 두 파일의 권한은 `0600`입니다. 같은 계정이 두 경로 모두에 접근할 수 있으므로 기기의 로그인 계정과 백업을 보호하세요. **자동 연결 해제**는 앱의 기록을 지웁니다. 운영체제의 자동 연결도 중지하려면 NetworkManager에서 해당 연결의 자동 연결 설정을 따로 확인하세요.

## 카메라 화면과 AI에 보내는 사진

1.3.0부터 [영상 처리 코드](../server/tele/vision.py)는 카메라가 보내는 첫 영상부터 화면을 보여 줍니다. 아래 규칙은 미리보기, 동의 후 시작한 가족 통화 영상, AI 지원에서 질문이나 진행 상황을 보낼 때의 사진에 공통으로 적용됩니다.

| 카메라 상태 | 사용하는 영역 |
|---|---|
| 첫 인식을 기다리는 중, 휴대전화 미검출, 검출 모델 사용 불가 | 카메라에 잡힌 전체 화면을 씁니다. 직전 휴대전화의 기울기 보정값은 적용하지 않습니다. |
| 휴대전화 검출 | 경계 상자 안을 잘라 크게 보여 줍니다. 테두리가 뚜렷하면 [수평과 원근을 보정](#휴대전화-수평-보정)합니다. |
| 카메라 영상 자체가 없음 | 현재 표시를 지우고 새 위치 입력을 받지 않습니다. 카메라 연결을 확인하세요. |

선택한 영역의 비율을 유지하며 세로 480 × 960 영상에 넣고 바깥 여백을 단색으로 채웁니다. AI 안내와 헬퍼 웹의 자동 격자는 여백을 제외한 영역에서 경계선 밀도에 따라 가로 2·4·8칸을 선택합니다. 세로 칸 수는 각 칸의 높이가 너비에 가장 가까워지도록 정합니다.

온라인 AI 지원에서는 질문이나 진행 상황을 보낼 때마다 같은 프레임의 같은 영역으로 JPEG 두 장을 만듭니다. 두 사진 모두 바깥 여백을 제외합니다.

| 사진 | 영상 처리 | 쓰임 |
|---|---|---|
| 원본 영역 `image` | 원본을 미리 축소하지 않습니다. 휴대전화 수평 보정 시 네 모서리를 모두 담아 가로·세로 픽셀 수가 달라질 수 있습니다. | 글씨와 아이콘을 읽습니다. |
| 격자 사진 `overlay` | 미리보기에서 같은 영역에 격자와 칸 이름을 그립니다. | 누를 곳을 가리킬 칸이나 격자 교차점을 고릅니다. |

기기는 전송 당시의 화면 영역과 격자 크기를 이용해 [AI가 지정한 위치](services.md#ai-지원의-위치-표시)를 480 × 960 영상 좌표로 바꿉니다. `cell`이면 해당 칸을 반투명하게 채우고 테두리를 그립니다. `point`이면 고른 칸의 한 모서리를 중심으로 반투명 원을 그립니다. 4열 8행 격자에서 B3의 오른쪽 아래와 C4의 왼쪽 위는 같은 교차점입니다.

전체 화면과 휴대전화 확대 화면이 바뀌거나 이전 검출 상자와 새 상자의 겹침 비율이 크게 줄면 기기는 영역 번호(`revision`)를 올리고 이전 표시를 지웁니다. AI 응답이나 [가족이 보낸 위치](../client/README.md#guide-channel-and-phone-geometry)의 번호가 현재와 다르면 표시하지 않습니다. 손떨림 정도의 작은 변화는 같은 영역으로 봅니다.

원의 반지름은 영상에서 칸의 짧은 변 길이를 3으로 나눠 14~42픽셀 범위로 제한하고 반올림합니다. 사각형과 원 모두 안쪽은 `opacity` 값만큼 색을 섞고, 가장자리는 흰색 바깥 선과 선택한 색의 안쪽 선을 겹쳐 그립니다. 이 설정은 가족 통화에서 헬퍼가 직접 그리는 표시에 적용되지 않습니다.

`none`이거나 [해당 단계의 웹 검색과 HTTPS 출처 확인](services.md#휴대전화-지원의-조건부-검색)에 실패하면 위치를 표시하지 않습니다. 기다리는 중에 휴대전화를 옮기거나 화면이 바뀌면 안내와 실제 위치가 달라질 수 있습니다. 누르기 전에 이름과 모양을 다시 확인하세요.

**통화나 AI 지원을 시작하기 전에는 휴대전화 주변을 치우고 비밀번호, 인증번호, 결제 정보와 사적인 알림을 가리세요.** 손으로 가리거나 휴대전화를 꺼내면서 검출이 끊기면 주변이 다시 보일 수 있습니다. 사진을 보낼 때마다 미리보기를 확인하세요. 카메라가 개인정보를 자동으로 가려 주지 않습니다.

## 휴대전화 검출

Camera Module 3(IMX708)가 2304×1296 10비트 센서 모드를 지원하면 전체 화각을 사용해 1536×864로 줄입니다. 지원되는 카메라에서 연속 자동 초점과 근거리 범위를 켭니다. 모드가 없는 모듈은 기본 센서 설정을 사용합니다. 기기의 회전 설정은 유지됩니다.

YOLO는 긴 변 640, 448, 224픽셀 순으로 검사하고 COCO 휴대전화 점수 0.25 이상인 중앙 세로 물체를 찾으면 멈춥니다. 좌우 경계 예측이 화면 폭의 0.8% 이하로 벗어나면 프레임 안으로 제한합니다. 더 많이 벗어나거나 위아래가 잘린 후보는 제외합니다. 가까운 위치에서 다시 검출하면 넓어진 쪽은 즉시 반영하고 좁아진 쪽만 이전 좌표와 섞어 떨림을 줄입니다. 휴대전화를 다시 찾으면 전체 화면에서 자동으로 확대 화면으로 돌아갑니다. 네 모서리가 모두 보이도록 거치하세요.

모의 입력은 기준 휴대전화와 촬영 영역을 약 6 px/mm로 그립니다. 실제와 같은 YOLO 검출을 먼저 시도하고, 모의 입력에서만 가중치가 없거나 미검출이면 설계 경계를 사용합니다. [격자 계산과 시험](services.md#화면-비율과-밀도에-맞춘-격자)

## 휴대전화 수평 보정

`TELE_ROTATION`은 카메라를 장착한 방향에만 적용합니다. 예를 들어 90°에서 270°로 바꾸면 상하가 뒤집힌 영상이 180° 돌아갑니다. 운영체제의 세로 화면 설정에는 영향이 없습니다.

1. 실제 카메라에서 YOLO가 휴대전화를 찾을 때마다 [수평 보정 코드](../server/tele/leveling.py)가 상자 안의 긴 선분을 분석합니다. 네 변마다 보이는지, 중심에서 얼마나 떨어졌는지, 어느 쪽으로 기울었는지를 구합니다.
2. Pi의 12→16→2 신경망이 이 특징으로 전체 회전과 원근에 따른 위아래 가로선의 기울기 차이를 예측합니다. 연속 검출에서 작은 흔들림만 완화합니다. 휴대전화를 놓친 경우 이전 예측을 버립니다.
3. 네 모서리가 보정 뒤 어디로 이동할지 계산하고, 그 네 점을 모두 담을 바탕을 만듭니다. 그 위에 회전과 원근 보정을 한 번에 적용합니다. 바탕에 새로 생긴 빈 곳은 단색으로 채우며 검출 영역 바깥을 더 촬영해 붙이지 않습니다. 미리보기, AI 입력 두 장과 가족 통화 영상은 같은 결과를 사용합니다.

검출 영역이 원본 영상의 왼쪽이나 오른쪽 끝에 폭의 1% 이내로 다가가면 부모님 화면에서 반대 방향으로 조금 옮기도록 안내합니다. 여유가 3%를 넘거나 검출이 끊기면 문구를 숨깁니다. 이 안내는 카메라 화면 밖에 둡니다. 실제로 촬영되지 않은 부분은 복원할 수 없으므로 안내가 계속되면 카메라의 중심과 거치대 위치도 확인하세요.

가중치가 없거나 테두리가 불명확한 경우, 선들의 방향이 충돌하는 경우, 예측한 회전이 ±9° 또는 기울기 차이가 ±5° 범위를 벗어난 경우에는 해당 검출 영역을 그대로 표시합니다. 전화기 자체가 검출되지 않으면 이전 표시를 지우고 기울기 보정 없이 카메라 전체 화면을 보여 줍니다.

설치 시 `python3 fetch_model.py`가 [합성 투영 데이터로 학습](../server/tele/train_level.py)하고 검증을 통과한 가중치를 `models/level-v1.xml`에 저장합니다. 실제 카메라 사진은 학습에 쓰지 않습니다. 기존 기기에서 이 모델만 다시 만들려면 `~/tele`에서 `python3 -m tele.train_level`을 실행한 뒤 `systemctl --user restart tele-helper`로 앱을 다시 시작하세요. [실기기와 합성 화면 측정](verification.md#휴대전화-수평-보정)

## 검증 및 자료 출처

`Tele-Advisor_Astra.zip`의 `handoff.json`, `design/model.py`, `design/verify.py`, `checks.json`을 대조했습니다. 원본의 `python tools/check_handoff.py`로 70개 파일의 해시, 19개 STL과 두 뷰어의 64개 객체 일치를 확인했습니다. 원본 설계 검사는 기준 화면의 1,485개 표본점 모두가 렌즈에서 보이고 정면의 한 시점에서 가려졌다고 기록합니다. 옆이나 위에서 볼 때의 가림, 실물 조립과 발열, 초점, 전도 안정성은 이 계산으로 보증할 수 없습니다.

- [공개 조립도](https://tele-advisor.xoild.chatgpt.site/)의 사용자 제공 사본에서 형상 배열만 [astra.json](assets/astra.json)으로 가져왔습니다. 원본 사이트 소스 커밋은 `26d26c9e150eb77e10f29e6dd189448d67d0468b`입니다. [WebGL 뷰어](assets/cad.js)는 이 배열의 조립 좌표와 분해 간격을 그대로 읽고, 전면 화면 예시 대신 [Qt 홈 화면](assets/home.png)을 표시합니다. 이 화면은 PC에서 별도 입력 없이 렌더링한 한국어 UI입니다.
- 3D 기능을 지원하지 않으면 원본의 `preview/assembled.png`를 표시합니다. 이 그림에는 두 화면 모두 설계 단계의 예시가 들어 있습니다. 실제 작동 사진은 포함하지 않았습니다.
- 모델 개정 시 `sites/tele-advisor/dist/viewer.js`의 `shapes` 배열과 조립 렌더링을 함께 갱신합니다. 배열의 객체 순서, `display` 식별자, 전면 화면의 크기와 위치가 바뀌면 [뷰어](assets/cad.js)의 화면 매핑과 각 시점을 확인합니다. 카메라나 거치대가 바뀌면 [모의 입력](../server/tele/vision.py)도 새 설계값에 맞춥니다.

## USB 이어폰과 마이크

마이크가 달린 **디지털 USB 오디오** 이어폰과 USB 데이터 통신이 되는 변환 어댑터를 사용하세요. [안드로이드 USB 헤드셋 규격](https://source.android.com/docs/core/interaction/accessories/headset/usb-headset-spec)은 디지털 USB 오디오를 전제로 합니다. 아날로그 신호만 받는 제품이나 충전 전용 어댑터는 이 경로로 동작하지 않습니다. USB-C 단자의 모양만으로 호환 여부를 판정할 수 없습니다.

1. 설정에서 기기 소리를 낮춘 뒤 이어폰을 연결하고 **디버깅**을 끄세요. 모드 전환 후 기기를 다시 시작할 필요가 없습니다.
2. 와이파이 옆에 **녹색 헤드셋**이 보이면 이어폰과 마이크가 모두 감지된 상태입니다. **빨간 사선**이 보이면 설정에서 ‘USB 이어폰’과 ‘마이크’ 중 어느 쪽이 미연결인지 확인하세요. 출력만 보이면 입력도 사용할 수 있는 프로필을 앱이 한 번 찾습니다.
3. **AI 목소리 설정 → 기기에서 읽기 → 한국어 듣기**로 재생을 확인하세요. 마이크는 **AI와 대화하기**에서 짧게 말한 뒤 전사문으로 확인할 수 있습니다. 전사에는 실제 API 요청이 발생합니다.
4. 인식이 안 되면 `lsusb`, `arecord -l`, `aplay -l`, `wpctl status` 순서로 USB 장치, 녹음, 재생, PipeWire 경로를 확인하세요. 장치가 보이지 않으면 데이터용 어댑터와 다른 USB 포트로 확인합니다.

확인한 Raspberry Pi 5에는 리눅스의 [snd-usb-audio](https://docs.kernel.org/sound/alsa-configuration.html#module-snd-usb-audio)가 설치돼 있습니다. 기기에 이어폰을 연결하기 전에는 모듈이 로드되지 않을 수 있습니다. [검증 범위](verification.md#usb-음성과-디버깅-전환)를 참고하세요.

### 가족 통화의 USB 음성 경로

1.3.1의 [통화 코드](../server/tele/remote.py)는 `TELE_AUDIO_DEVICE=usb`에서 녹음과 재생을 따로 관리합니다. 디버깅을 켜거나 오프라인 연습을 선택하면 실제 입출력을 열지 않습니다.

- 통화를 시작할 때 장치 검색이나 양방향 프로필 전환이 진행 중이면 최대 3초 기다립니다. [PipeWire 장치](../server/tele/services/usb_audio.py)의 입력과 출력 각각을 `object.serial`로 고정합니다. 이때 없는 쪽은 해당 통화 동안 사용하지 않습니다.
- 마이크가 깨어나는 동안 같은 읽기 작업을 유지하고 20밀리초 단위로 무음을 보냅니다. 입출력 대기가 5초를 넘거나 파이프가 끊어지면 해당 프로세스를 닫습니다. 이미 한 번 이상 정상 작동하고 같은 장치 번호가 확인될 때만 방향별 한 번 다시 엽니다. 놓친 소리는 재생하지 않습니다. 장치 목록 조회만 잠시 실패한 경우에는 실행 중인 스트림에 한해 최대 5초간 다음 확인을 기다립니다.
- 실제 분리나 장치 번호 변경이 확인되면 해당 방향을 중지합니다. 다른 마이크나 스피커로 자동 전환하지 않습니다. 이어폰을 다시 꽂고 양쪽이 감지되면 공유에 다시 동의하고 새 통화를 시작하세요.
- [헬퍼 웹](../client/README.md#브라우저에서-지원하기)의 마이크는 PC나 Mac에서 선택합니다. 브라우저 권한을 확인하고 통화 중에 다시 켤 수 있습니다. 양쪽 모두 소리가 들리는지는 각자 말을 주고받으며 확인하세요.

## Speech and cooling

The device defaults to on-device speech. On the tested 8 GB Pi 5, the three language packs and model directory used about 92 MiB and the Python environment used another 344 MiB. The model uses three CPU threads. Leave room for airflow and check cooling with the enclosure fitted. In a back-to-back [synthesis check](verification.md#기기-낭독과-openai-전환), the Pi briefly reported a soft temperature limit.

Use a digital USB Audio Class headset with microphone and a data-capable adapter. Check `arecord -l`, `aplay -l` and `wpctl status`. A dummy sink can accept audio without producing sound. With `TELE_OFFLINE=0`, clear Debugging in Settings, confirm both endpoints and try each language at low volume. Verify speech intelligibility and that recording stops playback.

In USB mode a family call waits briefly for device discovery, then pins the Pi’s microphone and output separately. If either disappears, that direction stops. Reconnect the headset and start a new call with fresh consent. The helper can retry microphone permission or switch the computer’s input during the current call.

## Camera setup

On a supported IMX708 the app requests the 2304×1296 10-bit full-width sensor mode and scales to 1536×864. Continuous autofocus and the close focus range are enabled when supported. Keep all four phone corners in view. Small lateral prediction errors up to 0.8% of the frame width are clipped at the image boundary.

Put the phone in the rear dock facing the camera on the back of the front display. Reach in from the side to tap the phone. The Astra design assumes a portrait 7-inch Touch Display 2 and a standard Camera Module 3. The 83 × 168 × 12 mm reference phone sits about 163.57 mm from the lens. The nominal field is 122.31 × 212.45 mm.

Check all four corners with a non-sensitive test screen. Configure the OS display orientation separately from `TELE_ROTATION` (90° by default, 270° for an inverted mount). Verify text focus, screen reflections, finger occlusion, phone removal and pointer alignment on real hardware. The supplied CAD checks and mock camera cannot establish real-world detection accuracy or mechanical safety.

The preview, family video and both guidance JPEGs use the entire camera image while detection starts, when it misses the phone or if the detector is unavailable. **Remove private items from the whole field of view before sharing or sending an update.** Losing detection can expose the surroundings again. A change between the full image and the phone crop or a large shift in the detected area clears the previous mark.

Each live detection feeds edge features to a small network trained on synthetic projections on the Pi. It estimates roll and perspective independently of the mount setting. Unreliable estimates leave the crop unchanged. The output canvas fits all four transformed corners without sampling outside the crop. If the box approaches a side of the sensor frame, a local prompt below the preview indicates which way to move the phone. The Pi sends the current area at native detail and as a gridded copy from the preview, both without the outer margins.

A low-confidence answer triggers one web check with the same images. That check must return a valid HTTPS source. The Pi uses the image bounds at the time of the request to highlight a whole cell or to center a circle on one of its four corners. It leaves the preview unmarked when the model selects `none`, the view has changed to a different revision or the search check fails. If the phone or screen has moved, check the control before tapping.
