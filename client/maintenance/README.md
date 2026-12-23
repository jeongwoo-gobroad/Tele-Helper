# 소유자 PC에서 라즈베리파이 관리하기

기기를 관리할 권한이 있는 소유자가 **한 대의 PC 또는 Mac**을 등록해 두면 [헬퍼 웹](https://tele-helper.xoild.chatgpt.site/)에서 SSH 연결을 시작할 수 있습니다. 이 기능은 별도 설치가 필요합니다. 기기의 관리 서비스가 켜져 있는 동안에는 부모님의 화면 공유 동의나 통화 없이도 등록한 컴퓨터에서 접속할 수 있습니다. 관리 도구는 카메라와 마이크를 켜지 않습니다.

앱에서 [설정 → 디버깅](../../docs/ui.md#디버깅-전환)을 체크하면 소프트웨어 업데이트 중 카메라와 오디오를 모의 처리합니다. 해제하면 실제 입출력으로 돌아갑니다. SSH의 인증 방식과 접속 가능 여부는 그대로 유지됩니다.

|확인 단계|필요한 정보|확인하는 곳|
|---|---|---|
|연결 정보 발급|헬퍼 웹 로그인|Sites|
|한 번의 연결 요청|연결 번호와 일회용 터널 비밀번호|Sites|
|등록된 컴퓨터 확인|소유자 개인 키로 서명한 요청|라즈베리파이|
|접속 대상 확인|미리 등록한 SSH 호스트 공개 키|소유자 컴퓨터의 OpenSSH|
|운영체제 로그인|라즈베리파이 계정에서 허용하는 SSH 인증 수단|기기의 기존 SSH 서버|

**터널 비밀번호는 SSH 로그인 권한을 부여하지 않습니다.** 운영체제 계정, 헬퍼 로그인, 터널 발급 정보는 서로 독립적입니다. 이 도구는 기존 SSH 서버의 계정, 인증 정책, 권한을 변경하지 않습니다.

## 처음 한 번만 준비하기

이미 등록한 컴퓨터라면 [평소 접속 절차](#평소-접속-절차)로 이동하세요. 새로 설치할 때는 기기를 직접 확인할 수 있는 환경에서 시작합니다. 기기에는 [서버 파일](../../server/)과 의존성이 설치되어 있고, `~/tele/.env`에 `TELE_SITE`와 `TELE_DEVICE_TOKEN`이 설정되어 있어야 합니다. 기기의 기존 OpenSSH가 `127.0.0.1:22`에서 접속을 받아야 합니다.

### 1. 소유자 컴퓨터에 도구 설치

컴퓨터에 `uv`와 OpenSSH 클라이언트가 필요합니다. Windows에서는 PowerShell을, macOS에서는 터미널을 사용하세요. 저장소를 내려받은 뒤 [pyproject.toml](../../pyproject.toml)이 있는 **저장소 최상위 폴더**에서 실행합니다. 설치에 `client/maintenance/`와 `server/tele/ssh_link/` 두 폴더가 모두 필요합니다.

```sh
uv tool install . --python 3.12
tele-ssh --init
```

`tele-ssh`를 찾지 못하면 `uv tool update-shell`을 실행하고 새 터미널을 엽니다. 이미 `owner.pem`이 있으면 초기화가 덮어쓰지 않고 중단됩니다.

|파일|보관 위치와 용도|
|---|---|
|`owner.pem`|소유자 컴퓨터의 Ed25519 개인 키. 등록 요청에 서명합니다.|
|`maintenance.pub`|같은 컴퓨터의 공개 키. 이 파일만 기기에 등록합니다.|
|`known_hosts`|아래에서 만드는 기기 SSH 호스트 키 확인용 파일입니다.|

세 파일은 Windows의 `$HOME\.tele-helper` 또는 macOS의 `~/.tele-helper`에 둡니다. `owner.pem`에는 별도 암호가 걸리지 않습니다. 개인 계정만 읽을 수 있도록 폴더 접근 권한을 확인하고 동기화 폴더, 저장소, 채팅, 기기로 복사하지 마세요. Windows에서는 폴더의 보안 탭에서 접근 권한을 확인하세요.

### 2. 기기와 컴퓨터의 공개 키 대조

라즈베리파이에서 직접 또는 이미 신뢰하는 관리 경로로 아래 명령을 실행합니다. 기기의 SSH 호스트 키 지문을 기록해 두세요.

```sh
cd "$HOME/tele"
mkdir -p state "$HOME/.config/systemd/user"
chmod 700 state
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

이제 **소유자 컴퓨터**에서 아래 두 예시 중 하나를 실행합니다. `PI_USER@PI_HOST`는 기존에 호스트 키를 확인해 둔 기기 계정과 주소로 바꿉니다. 이 단계의 `scp`는 기기와 직접 연결되는 기존 SSH 경로를 사용합니다. 호스트 키 오류가 나면 기기 주소와 지문을 다시 확인하세요.

**Windows PowerShell**

```powershell
$Pi = 'PI_USER@PI_HOST'
$OwnerDir = Join-Path $HOME '.tele-helper'
scp -o StrictHostKeyChecking=yes "${Pi}:/etc/ssh/ssh_host_ed25519_key.pub" "$OwnerDir/pi-host.pub"
ssh-keygen -lf "$OwnerDir/pi-host.pub"
ssh-keygen -lf "$OwnerDir/maintenance.pub"
scp -o StrictHostKeyChecking=yes "$OwnerDir/maintenance.pub" "${Pi}:tele/state/setup-owner.pub"
```

**macOS 터미널**

```sh
pi='PI_USER@PI_HOST'
scp -o StrictHostKeyChecking=yes "${pi}:/etc/ssh/ssh_host_ed25519_key.pub" "$HOME/.tele-helper/pi-host.pub"
ssh-keygen -lf "$HOME/.tele-helper/pi-host.pub"
ssh-keygen -lf "$HOME/.tele-helper/maintenance.pub"
scp -o StrictHostKeyChecking=yes "$HOME/.tele-helper/maintenance.pub" "${pi}:tele/state/setup-owner.pub"
```

컴퓨터에 복사된 `pi-host.pub`의 지문이 기기에서 확인한 지문과 정확히 일치할 때만 진행합니다. 기기에 접속할 때 매번 로컬 포트가 달라지므로 전용 파일에 `tele-helper`라는 고정 이름으로 호스트 키를 등록합니다. 이미 파일이 있으면 기존 등록을 먼저 확인하세요.

```powershell
# Windows PowerShell
$HostFile = Join-Path $OwnerDir 'known_hosts'
if (Test-Path -LiteralPath $HostFile) { throw '기존 호스트 키를 먼저 확인하세요.' }
$PublicKey = (Get-Content -LiteralPath "$OwnerDir/pi-host.pub" -Raw).Trim()
"tele-helper $PublicKey" | Set-Content -LiteralPath $HostFile -Encoding ascii
```

```sh
# macOS
(set -C && printf 'tele-helper %s\n' "$(cat "$HOME/.tele-helper/pi-host.pub")" > "$HOME/.tele-helper/known_hosts")
```

### 3. 라즈베리파이에서 관리 서비스 켜기

기기에서 `ssh-keygen -lf "$HOME/tele/state/setup-owner.pub"`를 실행하고 **소유자 컴퓨터에서 확인한 `maintenance.pub`의 지문**과 대조합니다. 이전에 등록한 컴퓨터가 있으면 먼저 아래 등록 해제 절차를 진행하세요.

지문이 일치하면 앱을 실행하는 기기 사용자 계정으로 다음을 실행합니다. 일반 터치 앱 설치 과정에서는 이 서비스를 활성화하지 않습니다.

```sh
(
  set -e
  cd "$HOME/tele"
  if [ -e state/maintenance.pub ]; then
    echo '기존 소유자 등록을 먼저 확인하세요.'
    exit 1
  fi
  install -m 600 state/setup-owner.pub state/maintenance.pub
  install -m 644 deploy/tele-maintenance.service "$HOME/.config/systemd/user/"
  systemctl --user daemon-reload
  systemctl --user enable --now tele-maintenance.service
  systemctl --user status --no-pager tele-maintenance.service
  loginctl show-user "$USER" -p Linger
)
```

이 [사용자 서비스](../../server/deploy/tele-maintenance.service)는 `~/tele/state/maintenance.pub`가 있을 때만 시작합니다. `Linger=yes`인 기존 기기는 부팅 시 사용자 서비스가 시작되고 로그아웃 후에도 유지됩니다. 새 기기에서 `Linger=no`라면 로그인 전후의 상시 운영이 필요한지 먼저 결정하세요. 이 동작을 원할 때만 기기 관리자가 `sudo loginctl enable-linger "$USER"`를 실행합니다. 이 설정은 해당 계정의 다른 사용자 서비스에도 적용됩니다.

## 평소 접속 절차

1. 기기가 켜져 있고 네트워크에 연결됐는지 확인합니다. [헬퍼 웹](https://tele-helper.xoild.chatgpt.site/)에 로그인한 뒤 상단 **SSH** 버튼을 눌러 **SSH 연결** 창을 엽니다.
2. **직접 연결** 또는 **중계 연결**을 고르고 **SSH 연결 정보 발급**을 누릅니다. 연결이 준비될 때까지 이 창을 유지합니다.
3. 등록한 컴퓨터의 터미널에 웹에서 복사한 `tele-ssh` 명령을 실행합니다. 명령의 `--user` 뒤에 로그인 아이디 또는 `PI_USER`가 표시됩니다. 기기의 SSH 계정과 다르면 그 부분을 바꾸세요. 직접 실행할 때 `--user`를 생략하면 컴퓨터에서 계정을 묻습니다. 부모님 화면의 표시 이름과는 별개입니다.
4. 터미널에서 물을 때만 일회용 터널 비밀번호를 입력합니다. 명령줄 인수나 환경변수에 넣지 마세요. 복사했다면 사용 후 클립보드와 클립보드 기록을 정리합니다.
5. 연결이 준비되면 컴퓨터의 OpenSSH가 자동으로 열립니다. 이때부터는 기존 라즈베리파이 계정으로 인증합니다. 작업이 끝나면 SSH에서 `exit`를 실행하고 웹에서 로그아웃합니다.

기본 실행은 `ssh -F none`으로 개인 SSH 설정을 건너뛰고 `HostKeyAlias=tele-helper`, 전용 `known_hosts`, `StrictHostKeyChecking=yes`, `ClearAllForwardings=yes`를 적용합니다. 인증에 별도 SSH 설정이 필요하면 아래 별도 클라이언트 방식을 사용하세요. 직접 운영하는 헬퍼 웹에 연결할 때만 `--site`로 본인이 신뢰하는 HTTPS 주소를 지정하세요. 터널 비밀번호가 이 주소로 전송됩니다.

**중계 연결**에서는 PC가 `--turn`으로 신뢰하는 제공사의 임시 TURN 설정 파일을 읽습니다. 기본 위치는 Windows의 `$HOME\Downloads\turn-credentials.json` 또는 macOS의 `~/Downloads/turn-credentials.json`입니다. 경로가 다르면 `--turn "파일경로"`로 지정합니다. [통화의 TURN 설정](../README.md#직접-연결이-어려울-때)과 같은 `urls`, `username`, `credential` 형식의 JSON 파일을 사용하며 최대 16 KiB입니다. 통화 화면에서 선택한 파일과는 별개입니다. 소유자 PC는 중계 후보만 제시하고 기기 응답에서 공용 UDP 후보를 선별합니다. 기기에서 외부 UDP 통신이 막히면 중계 연결도 실패할 수 있습니다.

### 네트워크가 바뀌면

PC와 기기는 연결할 때마다 새 주소를 수집합니다. 와이파이를 옮기거나 내부·공인 IP가 달라져도 기기 키와 소유자 키는 그대로 유지하세요. 호스트 키 경고가 뜨면 연결을 중단하고 직접 대조하세요.

연결이 잠시 불안정해도 같은 경로가 살아 있으면 기존 SSH를 계속 쓸 수 있습니다. 기존 경로가 실패하면 관리 도구가 이전 소켓을 닫고 기기는 새 요청 대기로 돌아갑니다. 터미널이 종료됐다면 헬퍼에서 새 번호와 비밀번호를 발급받아 접속하세요. 이전 명령이나 파일 전송이 얼마나 진행됐는지 확인한 뒤 필요한 작업만 이어가세요. 프로그램이 SSH 명령을 자동으로 다시 실행하지 않습니다.

기존 PC 도구를 업데이트할 때는 저장소 최상위에서 `uv tool install --force . --python 3.12`를 실행합니다. 기존 등록 키는 유지하며 `--init`은 다시 실행하지 않습니다.

### 별도 SSH 프로그램 하나를 사용할 때

웹에서 복사한 첫 명령에 `--listen`을 붙입니다. 터널 비밀번호를 입력하고 **SSH 연결 준비 완료**가 나오면 첫 터미널은 그대로 둡니다. 다른 터미널에서 `PORT`와 `PI_USER`를 화면의 포트와 기기 계정으로 바꿔 실행합니다.

```sh
ssh -F none -o HostKeyAlias=tele-helper -o StrictHostKeyChecking=yes -o UserKnownHostsFile=~/.tele-helper/known_hosts -o ClearAllForwardings=yes -p PORT PI_USER@127.0.0.1
```

이 모드에서는 별도 클라이언트가 호스트 키 검증과 SSH 로그인을 책임집니다. 리스너는 컴퓨터의 `127.0.0.1`에서 최대 60초 동안 첫 연결 한 개만 받습니다. 로컬의 다른 프로세스가 먼저 연결할 수 있으므로 신뢰하는 개인 컴퓨터에서 사용하세요. 연결이 끝나면 같은 포트로 다시 접속할 수 없습니다.

## 만료, 중지 및 등록 해제

- 웹에서 발급한 번호와 비밀번호로 최대 3분 안에 한 번 연결 요청을 보낼 수 있습니다. 로그인 세션 만료가 더 빠르면 그때 종료됩니다. 발급 창을 닫으면 브라우저가 취소를 요청합니다. 로그아웃하면 그 세션에 남은 발급 정보와 대기 중인 요청 및 응답이 무효화됩니다. 이미 성립한 SSH는 터미널에서 종료하세요.
- 컴퓨터의 연결 협상 제한은 75초입니다. 기기는 보통 8초마다 새 요청을 확인합니다. 오류가 나면 4초, 8초, 이후 최대 16초씩 기다리고 새 요청을 확인합니다. 요청을 전송한 뒤 60초 이내에 기기가 받아야 합니다. 기기가 제안을 받은 뒤 채널과 SSH 소켓을 여는 제한은 42초입니다. 양쪽 시계가 정확해야 합니다. 실패했다면 서비스 상태와 시간을 확인하고 새로 발급하세요.
- 한 번에 한 연결만 처리합니다. 기기는 자체 `127.0.0.1:22`로만 연결하며 전송 시간은 최대 1시간입니다. 프로그램 종료, 네트워크 단절, 전송 버퍼 한도 초과 시 더 일찍 끝날 수 있습니다. 긴 작업에는 시간 제한을 고려하세요.
- 일시 중지는 기기에서 `systemctl --user stop tele-maintenance.service`를 실행합니다. 다시 켤 때는 `systemctl --user start tele-maintenance.service`를 실행하세요.

컴퓨터를 분실했거나 등록을 해제할 때는 **기기에서 직접 또는 별도 신뢰 경로로** 아래를 실행합니다. 현재 관리 연결도 종료됩니다. 첫 파일은 등록된 소유자 공개 키이고 두 번째 파일은 설치 과정에서 복사한 공개 키입니다.

```sh
systemctl --user disable --now tele-maintenance.service
rm -f -- "$HOME/tele/state/maintenance.pub" "$HOME/tele/state/setup-owner.pub"
```

기존 SSH 계정과 헬퍼 웹 로그인은 그대로 유지됩니다. 노출 가능성이 있다면 각 계정의 인증 수단도 별도로 교체하세요. 새 컴퓨터를 등록할 때는 새 소유자 키 쌍으로 처음부터 진행합니다. 기기 호스트 키가 바뀌었다는 경고가 나면 접속을 멈추고 기기에서 지문을 다시 확인하세요.

## English quick start

From the repository root run `uv tool install . --python 3.12`, then `tele-ssh --init` once on the owner computer. Keep `~/.tele-helper/owner.pem` private. Verify both key fingerprints over an existing trusted route. Install only the owner public key as `~/tele/state/maintenance.pub` on the Pi. Pin the Pi SSH host key under the alias `tele-helper` in the computer’s `~/.tele-helper/known_hosts`. Install and explicitly enable the user service as shown above. This enables unattended owner access independently of screen sharing.

Sign in to the [helper site](https://tele-helper.xoild.chatgpt.site/), open **SSH 연결**, choose direct or TURN and issue a ticket. Keep the dialog open. Check that the value after `--user` is the Pi account. Replace the suggested login ID or `PI_USER` as needed. Run the command locally and enter the one-time password at the prompt. Without `--user`, the tool asks for the account locally unless you use `--listen`. The existing OpenSSH server still authenticates the OS account. Use `--listen` only for a separate pinned SSH client. End an active session with `exit`. To revoke access, disable the user service and remove the Pi's registered owner public key.

Both peers gather fresh network candidates at setup. If the path fails, the old stream closes and the Pi checks for new offers. Checks normally run every 8 seconds, with 4, 8 and then 16 seconds between attempts after errors. Issue a fresh ticket after disconnection and verify the status of any interrupted commands before proceeding. A changed IP address does not require re-registering either key.

[헬퍼 웹](../README.md) · [프로젝트 안내](../../README.ko.md) · [연결 도구 소스](tele_ssh/__init__.py) · [기기 서비스 소스](../../server/tele/maintenance.py)
