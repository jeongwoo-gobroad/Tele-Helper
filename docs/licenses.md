# Tele-Helper 라이선스 검토 및 제3자 고지

Tele-Helper source is distributed under [GNU GPL version 3](../LICENSE). Third-party libraries, model weights and services keep their own terms. [Third-party notices](#third-party-notices) appear below.

## 검토 결과

2026-12-22 기준으로 **현재 소스와 설치 방식에서 GPL-3.0과 직접 충돌하는 런타임 구성요소는 확인되지 않았습니다.** 근거는 아래의 패키지 라이선스, 검사한 Pi 설치본, 웹 앱 잠금 파일과 가중치의 배포 표시입니다. 재배포 경로에 따라 조건이 달라집니다.

- **소스 공개** 시 [GPL 전문](../LICENSE)과 저작권 고지, 수정 사실 및 날짜를 유지합니다. 웹 도우미의 압축된 자바스크립트를 받는 사람도 그 버전의 소스와 빌드 방법, 라이선스 고지를 확인할 수 있어야 합니다.
- **기기나 설치 이미지 배포** 시 포함된 각 라이브러리의 고지와 대응 소스, 필요한 설치 정보를 함께 점검합니다. 현 저장소는 Raspberry Pi OS 이미지나 전체 패키지 바이너리를 포함하지 않습니다.
- **서비스 운영**에는 API 제공자의 약관과 개인정보 처리 기준이 별도로 적용됩니다. 이 문서는 전체 운영체제·펌웨어의 권리관계, 코덱 특허 또는 모든 학습 데이터의 이용 권한까지 보증하지 않습니다.

판단 근거로 [GPL-3.0 제4~7조](https://opensource.org/license/gpl-3-0), [Apache Software Foundation의 GPLv3 호환성 안내](https://www.apache.org/licenses/GPL-compatibility.html), [Mozilla의 MPL과 GPL 결합 안내](https://www.mozilla.org/en-US/MPL/2.0/combining-mpl-and-gpl/)를 참조했습니다. MIT·ISC·BSD 부품의 저작권과 허가문, Apache-2.0의 라이선스 및 해당하는 NOTICE를 유지합니다.

## 라즈베리파이와 설치 도구

2026년 12월 23일 와이파이 기능을 추가하면서 기기의 `python3-gi`, `libglib2.0-0t64`, `network-manager` 패키지별 저작권 고지를 확인했습니다. 앱의 자동 연결 기록은 아래의 cryptography 패키지로 암호화합니다.

| 구성요소 | 적용 근거와 범위 |
| --- | --- |
| [Python 3](https://docs.python.org/3/license.html) | 현재 CPython 3 계열의 PSF 라이선스는 GPL 호환입니다. |
| [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) 6.9.0-2 | 공개 버전은 **GPL v3**입니다. Qt 라이브러리의 LGPL과 구분합니다. |
| [PyQt-WebEngine](https://www.riverbankcomputing.com/software/pyqtwebengine/) · [Qt WebEngine과 Chromium](https://doc.qt.io/qt-6/qtwebengine-licensing.html) | `python3-pyqt6.qtwebengine`은 기기에서 설치합니다. 공개 Python 바인딩은 GPL v3이며 Qt 부분도 GPL v3를 선택할 수 있습니다. Chromium은 구성요소별 조건을 따릅니다. 기기 이미지를 배포할 때 해당 빌드의 고지와 소스 제공 의무를 확인하세요. |
| [PyGObject](https://pygobject.gnome.org/) 3.50.0 · [GIO](https://docs.gtk.org/gio/)/GLib 2.84.4 | 와이파이 제어에 쓰는 OS 패키지 `python3-gi`와 `libglib2.0-0t64`의 주 라이선스는 LGPL-2.1-or-later입니다. 기기에 설치된 동적 라이브러리를 사용합니다. |
| [NetworkManager](https://networkmanager.dev/docs/api/latest/) 1.52.1 | Pi에서 별도 프로세스로 실행되는 운영체제 서비스입니다. 주 라이선스는 GPL-2.0-or-later입니다. 앱은 시스템 D-Bus로 요청하며 이 저장소에 서비스 실행 파일을 포함하지 않습니다. |
| [Qt 6](https://doc.qt.io/qt-6/licensing.html) · [Widgets](https://github.com/qt/qtbase/blob/dev/src/widgets/kernel/qwidget.cpp) · [SVG](https://doc.qt.io/qt-6/qtsvg-index.html) · [Wayland 클라이언트](https://github.com/qt/qtwayland/blob/6.8/src/client/qwaylanddisplay.cpp) | 확인한 공개 모듈에는 GPL v3 또는 LGPL v3 선택지가 있습니다. Pi OS의 동적 라이브러리를 사용합니다. LGPL 라이브러리를 함께 배포할 경우 그 라이브러리의 수정·교체 권리도 보존합니다. |
| [MeCab 및 Python 바인딩](https://packages.debian.org/trixie/python3-mecab) | Debian 패키지의 원저작물은 BSD-3-Clause, GPL-2.0-or-later 또는 LGPL-2.1-or-later 중 선택합니다. 기기에서 일본어 단어의 읽기를 찾습니다. |
| [MeCab IPADIC UTF-8](https://packages.debian.org/trixie/mecab-ipadic-utf8) | [BSD-3-Clause-with-ICOT-term 고지](https://metadata.ftp-master.debian.org/changelogs/main/m/mecab-ipadic/mecab-ipadic_2.7.0-20070801%2Bmain-3_copyright)를 따르는 별도 사전 데이터입니다. 저장소에 사전을 포함하지 않습니다. 기기 이미지에 사전을 넣어 배포할 때는 저작권 고지와 ICOT 조건을 포함한 전문을 유지하세요. |
| [Picamera2](https://github.com/raspberrypi/picamera2/blob/v0.3.39/LICENSE) 0.3.39-1 · [libcamera](https://github.com/libcamera-org/libcamera/blob/master/src/py/libcamera/py_main.cpp) | Python 카메라 인터페이스는 BSD-2-Clause, libcamera 코어와 확인한 Python 바인딩은 LGPL-2.1-or-later입니다. |
| [OpenCV](https://opencv.org/license/) 4.10.0+dfsg-5 | 4.5 이상은 Apache-2.0입니다. 영상 크기 조정과 격자 계산에 사용합니다. 과거 검출 시험만 DNN 모듈로 ONNX를 읽습니다. |
| [NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt) · [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | 각각 BSD-3-Clause, MIT-CMU 계열입니다. 배열 처리와 모의 카메라 그림에 사용합니다. |
| [aiortc](https://github.com/aiortc/aiortc/blob/1.11.0/LICENSE) 1.11.0-1 · [PyAV](https://github.com/PyAV-Org/PyAV/blob/v14.2.0/LICENSE.txt) 14.2.0-1 | 모두 BSD-3-Clause입니다. 브라우저 측은 내장 WebRTC API를 사용합니다. |
| [FFmpeg](https://ffmpeg.org/legal.html) 8:7.1.6-0+deb13u1+rpt1 | 확인한 Pi에서 `ffmpeg -L`은 GPL-2.0-or-later를 표시합니다. 빌드에 `--enable-gpl`이 있고 `--enable-nonfree`는 없습니다. 이 버전은 GPL v3를 선택할 수 있습니다. 다른 FFmpeg 빌드나 PyAV 휠에는 별도 확인이 필요합니다. |
| [Requests](https://github.com/psf/requests/blob/main/LICENSE) · [websocket-client](https://github.com/websocket-client/websocket-client/blob/v1.8.0/LICENSE) 1.8.0-2 · [python-dotenv](https://github.com/theskumar/python-dotenv/blob/main/LICENSE) | 앞의 두 패키지는 Apache-2.0, 환경 파일 로더는 BSD-3-Clause입니다. |
| [alsa-utils](https://github.com/alsa-project/alsa-utils/blob/master/aplay/aplay.c) · [WirePlumber](https://github.com/PipeWire/wireplumber/blob/master/src/tools/wpctl.c) | 외부 명령인 `arecord`와 `aplay`는 GPL-2.0-or-later, `wpctl`은 MIT입니다. |
| [PipeWire](https://docs.pipewire.org/page_man_pw-cat_1.html) 1.4.2 | 운영체제의 `pipewire-bin`에서 `pw-dump`, `pw-record`, `pw-play`를 별도 프로세스로 실행합니다. 기기 패키지의 주 고지는 Expat 및 LGPL-2.1-or-later입니다. 바이너리는 이 저장소에 포함하지 않습니다. |
| [SQLite](https://sqlite.org/copyright.html) · [systemctl](https://github.com/systemd/systemd/blob/main/src/systemctl/systemctl.c) | 이력 저장에 쓰는 SQLite는 퍼블릭 도메인입니다. 사용자 서비스와 종료를 제어하는 systemctl은 LGPL-2.1-or-later 외부 명령입니다. |
| [Noto Sans CJK](https://github.com/notofonts/noto-cjk/blob/main/Sans/LICENSE) | SIL OFL 1.1입니다. 시스템 글꼴을 사용하며 웹 안내에 글꼴 파일을 포함하지 않습니다. 글꼴 자체를 배포하면 별도 저작권 고지와 OFL 전문을 유지합니다. |
| [tqdm](https://github.com/tqdm/tqdm/blob/master/LICENCE) · [Paramiko](https://github.com/paramiko/paramiko/blob/main/LICENSE) | 가중치 다운로드 도구의 tqdm에는 MPL-2.0과 MIT 저작물이 섞여 있습니다. MPL 파일을 수정·재배포할 경우 해당 파일의 소스를 제공해야 합니다. Paramiko는 LGPL-2.1이며 PC에서 메일 계정을 기기에 연결하는 도구에 사용합니다. |

QR 표시에는 [python-qrcode](https://github.com/lincolnloop/python-qrcode/blob/main/LICENSE) 8.2-1을 사용합니다. 설치한 Debian 저작권 고지의 BSD-3-Clause는 GPL-3.0과 호환됩니다. 별도 사이트로 URL을 보내지 않고 기기에서 QR코드를 만듭니다.

소유자 PC의 SSH 연결 도구는 소스로 제공하며, 확인한 설치본은 [aiortc](https://github.com/aiortc/aiortc/blob/main/LICENSE) 1.18.0과 aioice 0.15.1(BSD-3-Clause), cryptography 49.0.0(Apache-2.0 또는 BSD-3-Clause), Requests 2.34.2(Apache-2.0)를 사용합니다. 설치본의 메타데이터와 기기의 패키지 고지를 대조했습니다. [OpenSSH](https://github.com/openssh/openssh-portable/blob/master/LICENCE)는 운영체제가 제공하는 별도 프로그램을 호출합니다. 이 저장소는 PC용 바이너리나 코덱을 재배포하지 않습니다. 설치 프로그램에 제3자 바이너리를 포함하려면 정확한 빌드별 고지 및 소스 제공 의무를 별도로 점검하세요.

[aiortc 1.11의 의존성 목록](https://github.com/aiortc/aiortc/blob/1.11.0/pyproject.toml)도 확인했습니다. [aioice](https://github.com/aiortc/aioice/blob/main/LICENSE)와 [pylibsrtp](https://github.com/aiortc/pylibsrtp/blob/main/LICENSE)는 BSD-3-Clause, [pyee](https://github.com/jfhbrook/pyee/blob/main/LICENSE)는 MIT, [pyOpenSSL](https://github.com/pyca/pyopenssl/blob/main/LICENSE)과 [google-crc32c](https://github.com/googleapis/python-crc32c/blob/main/LICENSE)는 Apache-2.0입니다. [cryptography](https://github.com/pyca/cryptography/blob/main/LICENSE)는 Apache-2.0 또는 BSD를 선택할 수 있습니다. 배포할 OS의 패키지별 조건은 `/usr/share/doc/<패키지>/copyright`도 대조하세요.

## 휴대전화 탐지 가중치

1.4.0부터 기기의 영상 처리와 기본 설치에는 휴대전화 검출 및 수평 보정 가중치가 필요하지 않습니다. 이전 버전의 검사를 재현하는 [다운로드 도구](../server/fetch_model.py)는 [LibreYOLO Web의 고정 리비전](https://huggingface.co/LibreYOLO/libreyolo-web/blob/4421dab86a8a00005a8ed349cf388234f5e3c4b1/README.md)에서 [yolo9_t.onnx](https://huggingface.co/LibreYOLO/libreyolo-web/blob/4421dab86a8a00005a8ed349cf388234f5e3c4b1/yolo9_t.onnx)만 별도로 받습니다. 8,444,297바이트이며, [영상 처리 코드](../server/tele/vision.py)가 확인하는 SHA-256은 다음과 같습니다.

```text
628cc6f139903089e49ef84955b1b343c459cc1a2baf431a950bf98b070c733a
```

이 리비전의 모델 카드는 **MIT**를 표시합니다. 개별 ONNX 옆에는 별도 LICENSE 파일이 없습니다. [LibreYOLO9t의 출처 설명](https://huggingface.co/LibreYOLO/LibreYOLO9t), [해당 제품군의 MIT 고지](https://huggingface.co/LibreYOLO/LibreYOLO9t/blob/main/LICENSE), [YOLOv9 변환 문서](https://www.libreyolo.com/docs/models/yolov9)도 대조했습니다. 이 자료는 배포자가 밝힌 권리관계를 나타냅니다. 모델의 출처를 학습 단계부터 독립 검증한 것은 아닙니다.

이 저장소에는 ONNX 바이너리가 없습니다. 가중치를 기기에 넣어 전달할 때 아래 MIT 고지를 함께 제공하세요. 다른 체크포인트로 바꿀 때는 [가중치별 조건 차이](https://github.com/LibreYOLO/libreyolo/blob/release/LICENSE)를 확인하고 출처와 해시, 고지도 갱신합니다.

별도의 [수평 보정 신경망](../server/tele/train_level.py)은 이 프로젝트의 GPL-3.0 코드가 NumPy로 생성한 투영 좌표와 OpenCV의 `ANN_MLP`로 기기에서 학습합니다. 이전 버전의 보정 검사를 위해 학습을 실행하면 `models/level-v1.xml`이 생성됩니다. 이 단계에 외부 학습 데이터나 추가 배포 가중치를 사용하지 않습니다.

## 기기 내 음성 합성

[KittenTTS 2 Mini의 고정 리비전](https://huggingface.co/KittenML/kitten-tts-2-mini/blob/8e89ae2a718ee4bb893c67d67657e520e6112faf/README.md)은 모델과 음색, 발음 변환 자료에 **Apache-2.0**을 명시합니다. 설치할 때 INT8 가중치 `kitten_tts_2_mini.onnx`, 음색 파일 `voices_ko.npz`·`voices_ja.npz`·`voices_en.npz`, `vocab.json`과 `g2p/cmu_misaki_us.json`을 별도로 받아 SHA-256을 확인합니다. Git에는 가중치를 포함하지 않습니다. Tele-Helper는 자체 추론 코드를 사용하며 `kittenml` 패키지를 설치하지 않습니다.

| 용도 | 적용 근거와 범위 |
| --- | --- |
| 모델 실행 | [ONNX Runtime 1.32.0](https://github.com/microsoft/onnxruntime/blob/v1.32.0/LICENSE)은 MIT입니다. 함께 설치하는 [FlatBuffers](https://github.com/google/flatbuffers/blob/master/LICENSE)는 Apache-2.0, [Protobuf](https://github.com/protocolbuffers/protobuf/blob/main/LICENSE)는 BSD-3-Clause입니다. |
| 한국어와 미국식 영어 발음 | Debian의 [eSpeak NG 1.52.0](https://sources.debian.org/src/espeak-ng/1.52.0%2Bdfsg-5/debian/copyright/)을 `ko`와 `en-us`로 호출합니다. 본체는 GPL-3.0-or-later이며 일부 파일에는 별도 고지가 있습니다. 영어 발음 사전은 [CMUdict에서 변환한 자료](https://github.com/KittenML/KittenTTS/blob/main/kittenml/kittentts2_tiny/frontend/english.py)입니다. |
| 일본어 발음 | [Misaki 0.7.4](https://pypi.org/project/misaki/0.7.4/)의 일본어 모듈과 [mojimoji 0.0.13](https://github.com/studio-ousia/mojimoji/blob/master/LICENSE)은 Apache-2.0입니다. [jaconv 0.5.0](https://github.com/ikegami-yukino/jaconv), [fugashi 1.5.2](https://github.com/polm/fugashi), [unidic-lite 1.0.8](https://pypi.org/project/unidic-lite/1.0.8/)의 Python 코드는 MIT 조건을 적용합니다. [fugashi에 포함된 MeCab](https://github.com/polm/fugashi/blob/master/LICENSE.mecab)과 [UniDic 2.1.2 사전](https://github.com/polm/unidic-lite/blob/master/LICENSE.unidic)은 BSD-3-Clause 조건을 적용합니다. |

**모델을 기기와 함께 전달할 때** 설치 도구가 받은 [Apache-2.0 전문](https://www.apache.org/licenses/LICENSE-2.0)과 [CMUdict 저작권 고지·조건·면책문](https://github.com/cmusphinx/cmudict/blob/master/LICENSE)을 함께 제공합니다. 관련 저작권 고지와 해당하는 NOTICE를 보존하고 수정한 파일에는 변경 사실을 표시하세요. 실행 환경까지 배포하면 ONNX Runtime의 `ThirdPartyNotices.txt`와 각 패키지의 고지를 포함하고 eSpeak NG의 대응 소스 제공 조건도 따르세요.

## 웹 도우미와 소개 페이지

- 웹 도우미의 [Vinext](https://github.com/cloudflare/vinext/blob/main/LICENSE) 1.0.0-beta.5, [React와 React DOM](https://github.com/facebook/react/blob/main/LICENSE) 19.2.6, [Next.js](https://github.com/vercel/next.js/blob/canary/license.md) 16.3.4는 MIT입니다. [Drizzle ORM](https://github.com/drizzle-team/drizzle-orm/blob/main/LICENSE) 0.45.2는 Apache-2.0입니다.
- 기기의 메뉴와 버튼, 소개 페이지도 웹과 동일한 Lucide 도안을 사용합니다. `node client/export-icons.mjs`로 Qt용 SVG 요소와 [라이선스 원문](../server/tele/ui/LICENSE.lucide)을 함께 복사합니다. 실행 시 외부 아이콘 서버에 접속하지 않습니다.
- [Lucide React](https://github.com/lucide-icons/lucide/blob/main/LICENSE) 1.31.0의 라이선스 파일에는 ISC와 Feather 유래 아이콘에 대한 MIT 고지가 모두 있습니다. 아래에 설치본의 두 고지를 보존했습니다.
- 검사한 Sites 빌드의 npm 잠금 파일은 프로젝트 루트 외 893개 항목을 담고 있습니다. 직접 의존성의 라이선스 필드는 MIT, ISC, Apache-2.0 또는 MIT와 Apache-2.0 중 선택입니다. 잠금 파일에는 개발 도구와 다른 플랫폼용 선택 패키지도 포함됩니다. 예를 들어 sharp의 libvips는 LGPL, caniuse-lite의 데이터는 CC-BY-4.0입니다. 전체 설치 폴더를 배포할 때는 이런 부품도 별도로 검토해야 합니다.
- 소개 페이지의 SVG와 Qt 앱의 아이콘은 직접 그렸습니다. [Astra의 조립도](hardware.md)는 사용자 제공 모델의 형상과 렌더링을 사용합니다. 소개 페이지의 WebGL 뷰어는 자체 구현이며 기존 조립 사이트의 Three.js 코드는 포함하지 않습니다. 별도 설계 자료의 재배포 권한은 해당 권리자에게 확인하세요.

## 외부 서비스

OpenAI와 Google의 모델이나 SDK를 저장소에서 배포하지 않습니다. 서버는 HTTPS 요청을 보내며, Gmail은 별도 설정을 거쳐 SMTP로 보낼 수도 있습니다.

- [OpenAI 서비스 계약](https://openai.com/policies/services-agreement/)과 [사용 정책](https://openai.com/policies/usage-policies/)을 적용합니다. [음성 합성 안내](https://developers.openai.com/api/docs/guides/text-to-speech/)에 따라 사용자가 듣는 목소리가 AI 합성임을 표시합니다. 통화 전사와 화면 전송 전 참가자에게 처리 범위를 알리고 동의를 받습니다.
- 지도는 [카카오맵 검색 링크](https://apis.map.kakao.com/web/guide/)로 엽니다. 지도 데이터와 출처 페이지의 콘텐츠에는 각 제공자의 이용 조건과 저작권이 적용됩니다. 이 저장소에는 지도 타일이나 카카오 SDK를 포함하지 않습니다.
- Gmail 연결에는 [Google API 사용자 데이터 정책](https://developers.google.com/terms/api-services-user-data-policy)과 [Workspace 정책](https://developers.google.com/workspace/workspace-api-user-data-developer-policy)이 적용됩니다. OAuth 방식은 계정 확인용 `openid email`과 발송용 [gmail.send](https://developers.google.com/workspace/gmail/api/auth/scopes)를 요청합니다. [계정 연결 설명](services.md)에서 확인할 수 있습니다.

## Third-party notices

The notices below cover the helper's icons and common browser runtime components, plus the separately downloaded YOLO9 tiny model family. Keep applicable notices with copies and check each package's own license before bundling additional dependencies.

### Lucide React 1.31.0

~~~text
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
~~~

### MIT notices

Each of the following components retains its respective copyright. The common MIT permission and warranty text follows.

~~~text
MIT License

React, React DOM, React Server DOM Webpack and Scheduler
Copyright (c) Meta Platforms, Inc. and affiliates.

Vinext
Copyright (c) 2026 Cloudflare, Inc.

Next.js
Copyright (c) 2025 Vercel, Inc.

Rolldown
Copyright (c) 2024-present VoidZero Inc. & Contributors

Vite
Copyright (c) 2019-present, VoidZero Inc. and Vite contributors

Vite React plugins
Copyright (c) 2019-present, Yuxi (Evan) You and Vite contributors

Tailwind CSS
Copyright (c) Tailwind Labs, Inc.

LibreYOLO9t model family
Copyright (c) 2024 Kin-Yiu Wong and Hao-Tang Tsui

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
~~~
