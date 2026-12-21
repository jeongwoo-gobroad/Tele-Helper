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

[영상 처리 코드](../server/tele/vision.py)는 휴대전화 경계 상자 안을 잘라 비율을 유지하며 세로 480 × 960 영상에 넣고 바깥 여백을 단색으로 채웁니다. 경계 안에 알림이나 손가락이 보일 수 있으며 탐지 오류도 가능합니다. AI 안내와 헬퍼 웹의 자동 격자는 여백을 제외한 검출 영역에서 경계선 밀도에 따라 가로 2·4·8칸을 선택합니다. 세로는 각 칸의 높이가 너비에 가장 가까운 개수로 맞춥니다. AI에는 이 영역만 전송하고, 표시 위치는 다시 480 × 960 영상 좌표로 바꿉니다. [격자 계산과 시험](services.md) 모의 입력은 기준 휴대전화와 촬영 영역을 약 6 px/mm로 그립니다. 실제와 같은 YOLO 검출을 먼저 시도하고, 모의 입력에서만 가중치가 없거나 미검출이면 설계 경계를 사용합니다. COCO 휴대전화 점수 0.25 이상인 중앙 세로 물체를 찾습니다. 긴 변 640픽셀에서 실패하면 224픽셀로 축소한 뒤 여백을 채워 재검사합니다. 검출된 상자 위치를 이전 위치와 평활화하며, 실제 입력에서 찾지 못하면 공유 영상을 비웁니다. 모의 입력으로 실물 검출 성능을 판단할 수 없습니다.

## 검증 및 자료 출처

`Tele-Advisor_Astra.zip`의 `handoff.json`, `design/model.py`, `design/verify.py`, `checks.json`을 대조했습니다. 원본의 `python tools/check_handoff.py`로 70개 파일의 해시, 19개 STL과 두 뷰어의 64개 객체 일치를 확인했습니다. 원본 설계 검사는 기준 화면의 1,485개 표본점 모두가 렌즈에서 보이고 정면의 한 시점에서 가려졌다고 기록합니다. 옆이나 위에서 볼 때의 가림, 실물 조립과 발열, 초점, 전도 안정성은 이 계산으로 보증할 수 없습니다.

- [공개 조립도](https://tele-advisor.xoild.chatgpt.site/)의 사용자 제공 사본에서 형상 배열만 [astra.json](assets/astra.json)으로 가져왔습니다. 원본 사이트 소스 커밋은 `26d26c9e150eb77e10f29e6dd189448d67d0468b`입니다. [WebGL 뷰어](assets/cad.js)는 이 배열의 조립 좌표와 분해 간격을 그대로 읽고, 전면 화면 예시 대신 [Qt 홈 화면](assets/home.png)을 표시합니다. 이 화면은 PC에서 별도 입력 없이 렌더링한 한국어 UI입니다.
- 3D 기능을 지원하지 않으면 원본의 `preview/assembled.png`를 표시합니다. 이 그림에는 두 화면 모두 설계 단계의 예시가 들어 있습니다. 실제 작동 사진은 포함하지 않았습니다.
- 모델 개정 시 `sites/tele-advisor/dist/viewer.js`의 `shapes` 배열과 조립 렌더링을 함께 갱신합니다. 배열의 객체 순서, `display` 식별자, 전면 화면의 크기와 위치가 바뀌면 [뷰어](assets/cad.js)의 화면 매핑과 각 시점을 확인합니다. 카메라나 거치대가 바뀌면 [모의 입력](../server/tele/vision.py)도 새 설계값에 맞춥니다.

## Camera setup

Put the phone in the rear dock facing the camera on the back of the front display. Reach in from the side to tap the phone. The Astra design assumes a portrait 7-inch Touch Display 2 and a standard Camera Module 3. The 83 × 168 × 12 mm reference phone sits about 163.57 mm from the lens. The nominal field is 122.31 × 212.45 mm.

Check all four corners with a non-sensitive test screen. Configure the OS display orientation separately from `TELE_ROTATION` (90° by default, 270° for an inverted mount). Verify text focus, screen reflections, finger occlusion, phone removal and pointer alignment on real hardware. The supplied CAD checks and mock camera cannot establish real-world detection accuracy or mechanical safety.
