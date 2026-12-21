"""Connect Google on the desktop, then install one private mail credential on the Pi."""

import argparse
import getpass
import json
import posixpath
import re
import secrets
import warnings
from pathlib import Path

from . import authorize, gmail
from .common import ServiceError


def _secret(label):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(label)
        except getpass.GetPassWarning:
            raise ServiceError("입력이 감춰지는 터미널에서 실행해 주세요.") from None


def _address(config, name, prompt):
    match = re.search(rf"(?m)^[ \t]*(?:export[ \t]+)?{name}[ \t]*=[ \t]*['\"]?([^'\"#\s]+)", config)
    return match.group(1) if match else input(prompt).strip()


def _updated(config, sender, recipient, filename, oauth):
    key = "TELE_GMAIL_TOKEN" if oauth else "TELE_GMAIL_APP_PASSWORD_FILE"
    lines = [
        line for line in config.splitlines(keepends=True)
        if not re.match(r"^\s*(?:export\s+)?TELE_GMAIL_(FROM|TO|APP_PASSWORD_FILE|TOKEN)\s*=", line)
    ]
    prefix = "".join(lines)
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    return f"{prefix}TELE_GMAIL_FROM={sender}\nTELE_GMAIL_TO={recipient}\n{key}={filename}\n"


def _write_private(sftp, target, data):
    temporary = target + ".new-" + secrets.token_hex(12)
    with sftp.file(temporary, "wx") as stream:
        try:
            stream.chmod(0o600)
            stream.write(data.encode("utf-8"))
            stream.flush()
        except Exception:
            sftp.remove(temporary)
            raise
    try:
        sftp.posix_rename(temporary, target)
    except OSError:
        sftp.remove(temporary)
        raise


def _install(sftp, client_file: Path | None):
    root = posixpath.join(sftp.normalize("."), "tele")
    config_path = posixpath.join(root, ".env")
    with sftp.file(config_path, "r") as source:
        config = source.read().decode("utf-8")
    sender = _address(config, "TELE_GMAIL_FROM", "보내는 분의 구글 주소  ")
    recipient = _address(config, "TELE_GMAIL_TO", "받는 분의 메일 주소  ")
    gmail.validate_addresses(sender, recipient)
    if client_file:
        value = json.dumps(authorize.grant(client_file, sender))
        name = ".gmail.json"
    else:
        value = gmail.app_password(_secret("구글에서 발급한 16자리 앱 비밀번호 (일반 비밀번호 사용 금지)  "))
        gmail.smtp(sender, value)
        name = ".gmail-app-password"
    with sftp.file(config_path, "r") as source:
        if source.read().decode("utf-8") != config:
            raise ServiceError("도중에 기기 설정이 바뀌었어요. 새 설정을 확인해 주세요.")
    filename = posixpath.join(root, name)
    updated = _updated(config, sender, recipient, filename, bool(client_file))
    _write_private(sftp, filename, value)
    _write_private(sftp, config_path, updated)


def main():
    import paramiko

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Pi hostname or address in ~/.ssh/known_hosts")
    parser.add_argument("--user", required=True, help="Pi login")
    parser.add_argument("--oauth", type=Path, help="Google Desktop OAuth JSON instead of an app password")
    parser.add_argument("--restart", action="store_true", help="Restart the Pi app after installing the credential")
    args = parser.parse_args()
    try:
        with paramiko.SSHClient() as client:
            client.load_host_keys(str(Path.home() / ".ssh" / "known_hosts"))
            if not client.get_host_keys().lookup(args.host):
                raise ServiceError("먼저 SSH에서 기기의 호스트 키를 확인해 주세요.")
            client.connect(
                args.host, username=args.user, password=_secret("라즈베리파이 SSH 비밀번호  "),
                timeout=10, auth_timeout=15, look_for_keys=False, allow_agent=False,
            )
            client.get_transport().set_keepalive(20)
            with client.open_sftp() as sftp:
                _install(sftp, args.oauth)
            if args.restart:
                _, output, _ = client.exec_command("systemctl --user restart tele-helper.service", timeout=20)
                if output.channel.recv_exit_status():
                    raise ServiceError("인증 파일을 저장했어요. 기기에서 앱을 다시 시작해 주세요.")
    except ServiceError as exc:
        parser.exit(1, f"{exc}\n")
    except (OSError, KeyError, TypeError, ValueError, paramiko.SSHException, EOFError):
        parser.exit(1, "SSH 연결, 기기 설정 파일, 구글 인증 파일을 확인해 주세요.\n")
    message = "기기에 인증 파일을 저장했어요. 메일은 보내지 않았어요."
    if not args.restart:
        message += "\n적용하려면 기기에서 systemctl --user restart tele-helper.service 를 실행하세요."
    print(message)


if __name__ == "__main__":
    main()
