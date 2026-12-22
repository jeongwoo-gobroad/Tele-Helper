"""Unattended owner maintenance, independent of the camera and touch app."""

import asyncio
import logging
import os
import time
from pathlib import Path

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_ssh_public_key
from dotenv import dotenv_values

from .ssh_link import LABEL, Stream, proof, request, stream_ready

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("tele.maintenance")
# 새 요청의 유효 시간은 60초라서, 망이 돌아온 뒤에도 1분씩 쉬면 놓쳐요.
POLL_INTERVALS = (8, 4, 8, 16)


def authorize(offer, public_key, used, now):
    ticket, stamp = offer["id"], offer["stamp"]
    message = proof(ticket, stamp, offer["sdp"])
    if abs(now - stamp) > 75 or ticket in used:
        raise ValueError("expired or repeated")
    if not isinstance(public_key, Ed25519PublicKey):
        raise ValueError("invalid owner")
    public_key.verify(bytes.fromhex(offer["signature"]), message)
    used[ticket] = stamp + 76


async def serve(offer, api):
    pc = RTCPeerConnection(
        RTCConfiguration(iceServers=[RTCIceServer("stun:stun.l.google.com:19302")])
    )
    channel_ready = stream_ready(pc)

    @pc.on("datachannel")
    def opened(channel):
        if (channel_ready.done() or channel.label != LABEL or not channel.ordered
                or channel.maxPacketLifeTime is not None or channel.maxRetransmits is not None):
            channel.close()
            return
        channel_ready.set_result(Stream(channel))

    try:
        async with asyncio.timeout(42):
            await pc.setRemoteDescription(RTCSessionDescription(sdp=offer["sdp"], type="offer"))
            await pc.setLocalDescription(await pc.createAnswer())
            await api("ssh-answer", id=offer["id"], sdp=pc.localDescription.sdp)
            stream = await channel_ready
            if stream is None or stream.ended.is_set():
                return
            # 대상은 이 기기의 기존 OpenSSH 하나로 고정합니다. 로그인도 OpenSSH가 처리해요.
            reader, writer = await asyncio.open_connection("127.0.0.1", 22)
        LOG.info("Owner SSH transport opened")
        await stream.run(reader, writer)
    finally:
        await pc.close()
        LOG.info("Owner SSH transport closed")


async def main():
    os.umask(0o077)
    env = dotenv_values(ROOT / ".env", interpolate=False)
    site, token = env["TELE_SITE"], env["TELE_DEVICE_TOKEN"]
    keyfile = ROOT / "state" / "maintenance.pub"
    seen = {}
    errors = 0

    async def api(action, **values):
        return await asyncio.to_thread(request, site, token, action, **values)

    while True:
        try:
            key = load_ssh_public_key(keyfile.read_bytes())
            offer = await api("ssh-claim")
            if not offer.get("waiting"):
                now = int(time.time())
                seen = {ticket: end for ticket, end in seen.items() if end >= now}
                authorize(offer, key, seen, now)
                await serve(offer, api)
            errors = 0
        except Exception as exc:
            errors = min(errors + 1, len(POLL_INTERVALS) - 1)
            if errors == 1:
                LOG.warning("Owner maintenance unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(POLL_INTERVALS[errors])


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    LOG.setLevel(logging.INFO)
    asyncio.run(main())
