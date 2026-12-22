"""Owner PC connector. The existing OpenSSH client performs the login."""

import argparse
import asyncio
import getpass
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from aiortc import (
    RTCConfiguration, RTCIceServer, RTCIceTransportPolicy,
    RTCPeerConnection, RTCSessionDescription,
)
from cryptography.hazmat.primitives import serialization as keys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from tele_ssh_link import LABEL, Stream, check_sdp, proof, request, stream_ready

HOME = Path.home() / ".tele-helper"
SITE = "https://tele-helper.xoild.chatgpt.site"
DEFAULT_TURN = Path.home() / "Downloads" / "turn-credentials.json"


def create_key():
    HOME.mkdir(mode=0o700, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    with (HOME / "owner.pem").open("xb") as f:
        os.chmod(f.name, 0o600)
        f.write(key.private_bytes(keys.Encoding.PEM, keys.PrivateFormat.PKCS8, keys.NoEncryption()))
    public = key.public_key().public_bytes(keys.Encoding.OpenSSH, keys.PublicFormat.OpenSSH)
    (HOME / "maintenance.pub").write_bytes(public + b"\n")


def config(turn):
    if not turn:
        return RTCConfiguration(iceServers=[RTCIceServer("stun:stun.l.google.com:19302")])
    if turn.stat().st_size > 16384:
        raise ValueError("TURN")
    info = json.loads(turn.read_text(encoding="utf8"))
    urls = info["urls"]
    if isinstance(urls, str):
        urls = [urls]
    addresses = [s for s in urls if re.fullmatch(
        r"turns?:(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?::\d{1,5})?(?:\?transport=(?:udp|tcp))?", s
    )]
    if len({s.split(":")[1].split("?")[0].lower() for s in addresses}) != 1:
        raise ValueError("TURN")
    endpoint = next((s for s in addresses if s.startswith("turn:") and not s.endswith("=tcp")), addresses[0])
    return RTCConfiguration(
        iceServers=[RTCIceServer(endpoint, username=info["username"], credential=info["credential"])],
        iceTransportPolicy=RTCIceTransportPolicy.RELAY,
    )


def public_answer(sdp):
    import ipaddress

    def usable(line):
        if not line.startswith("a=candidate:"):
            return True
        fields = line.split()
        addr = ipaddress.ip_address(fields[4])
        return (fields[7] in ("srflx", "relay") and addr.is_global
                and not addr.is_multicast and fields[2].lower() == "udp")

    lines = [line for line in sdp.splitlines() if usable(line)]
    if not any(line.startswith("a=candidate:") for line in lines):
        raise ConnectionError("No public Pi candidates")
    return "\r\n".join(lines) + "\r\n"


async def pair(pc, ticket, password, turn, site, owner):
    channel = pc.createDataChannel(LABEL)
    stream = Stream(channel)
    ready = stream_ready(pc)

    def opened():
        if not ready.done():
            ready.set_result(stream)

    def closed():
        if not ready.done():
            ready.set_result(None)

    channel.on("open", opened)
    channel.on("close", closed)
    await pc.setLocalDescription(await pc.createOffer())
    sdp = pc.localDescription.sdp
    if turn:
        paths = [s for s in sdp.splitlines() if s.startswith("a=candidate:")]
        if not paths or any(" typ relay" not in s for s in paths):
            raise ConnectionError("TURN unavailable")
    stamp = int(time.time())
    signature = owner.sign(proof(ticket, stamp, sdp)).hex()
    await asyncio.to_thread(request, site, password, "ssh-offer", id=ticket,
                            sdp=sdp, stamp=stamp, signature=signature)
    while True:
        await asyncio.sleep(1.5)
        result = await asyncio.to_thread(request, site, password, "ssh-poll", id=ticket)
        if result.get("sdp"):
            answer = result["sdp"]
            check_sdp(answer)
            if turn:
                answer = public_answer(answer)
            await pc.setRemoteDescription(RTCSessionDescription(sdp=answer, type="answer"))
            if await ready is None or stream.ended.is_set():
                raise ConnectionError("WebRTC connection closed")
            return stream


async def local(stream, port, user, listen):
    connection = asyncio.get_running_loop().create_future()

    def accept(reader, writer):
        if connection.done():
            writer.close()
        else:
            connection.set_result((reader, writer))

    ssh = None
    async with await asyncio.start_server(accept, "127.0.0.1", port, backlog=1) as listener:
        try:
            print(f"SSH 연결 준비 완료 · 127.0.0.1:{port}", flush=True)
            if not listen:
                ssh = await asyncio.create_subprocess_exec(
                    shutil.which("ssh") or "ssh", "-F", "none", "-p", str(port),
                    "-o", "HostKeyAlias=tele-helper", "-o", "StrictHostKeyChecking=yes",
                    "-o", 'UserKnownHostsFile="' + (HOME / "known_hosts").as_posix() + '"',
                    "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
                    "-o", "ClearAllForwardings=yes", user + "@127.0.0.1",
                )
            ended = asyncio.create_task(stream.ended.wait())
            try:
                await asyncio.wait([ended, connection], timeout=60, return_when=asyncio.FIRST_COMPLETED)
                if not connection.done():
                    connection.cancel()
                    raise ConnectionError("No active client")
                endpoints = connection.result()
            finally:
                ended.cancel()
            listener.close()
            await stream.run(*endpoints)
            if ssh:
                return await asyncio.wait_for(ssh.wait(), 5)
            return 0
        finally:
            if ssh and ssh.returncode is None:
                ssh.terminate()
                await ssh.wait()


async def connect(args):
    owner = keys.load_pem_private_key((HOME / "owner.pem").read_bytes(), password=None)
    if not args.listen and not (HOME / "known_hosts").is_file():
        raise FileNotFoundError("known_hosts")
    password = getpass.getpass("헬퍼에서 발급받은 일회용 비밀번호: ").strip()
    if not re.fullmatch("[0-9a-f]{64}", password):
        raise ValueError("invalid ticket")
    pc = RTCPeerConnection(config(args.turn))
    try:
        async with asyncio.timeout(75):
            stream = await pair(pc, args.ticket, password, args.turn, args.site, owner)
        del password
        port = 35000 + int(args.ticket[:4], 16) % 14000
        return await local(stream, port, args.user, args.listen)
    finally:
        await pc.close()


def main():
    parser = argparse.ArgumentParser(description="Tele Helper 소유자용 SSH 연결")
    parser.add_argument("ticket", nargs="?", help="헬퍼가 발급한 연결 번호")
    parser.add_argument("--init", action="store_true", help="이 PC의 등록용 키 쌍 만들기")
    parser.add_argument("--turn", type=Path, nargs="?", const=DEFAULT_TURN, help="TURN JSON 파일")
    parser.add_argument("--listen", action="store_true", help="별도 SSH 프로그램 하나를 기다리기")
    parser.add_argument("--site", default=SITE)
    parser.add_argument("--user", help="라즈베리파이 SSH 계정 (생략하면 이 컴퓨터에서 입력)")
    args = parser.parse_args()
    if args.init:
        if (HOME / "owner.pem").exists():
            parser.error("이미 키가 있습니다. 기존 키를 유지합니다.")
        create_key()
        print("라즈베리파이에 등록할 공개 키", HOME / "maintenance.pub")
        return 0
    if not re.fullmatch("[a-f0-9]{32}", args.ticket or ""):
        parser.error("새 연결 번호가 필요합니다.")
    try:
        if not args.listen and args.user is None:
            args.user = input("라즈베리파이 SSH 계정: ").strip()
        if args.user is not None and not re.fullmatch("[a-z_][a-z0-9_-]*", args.user):
            parser.error("계정 이름을 확인하세요.")
        return asyncio.run(connect(args))
    except KeyboardInterrupt:
        return 130
    except FileNotFoundError:
        print("등록 키, 호스트 키, OpenSSH 또는 중계 파일을 확인해 주세요.", file=sys.stderr)
    except Exception as error:
        print(f"연결 실패 ({type(error).__name__}) · 기기와 중계 설정을 확인하고 새로 발급하세요.",
              file=sys.stderr)
    return 1
