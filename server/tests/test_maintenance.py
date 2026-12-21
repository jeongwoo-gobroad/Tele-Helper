"""Owner checks and in-memory channel lifecycles. No SSH, STUN or site connection."""

import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

from aiortc.exceptions import InvalidStateError
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tele.maintenance import authorize, serve
from tele.ssh_link import LABEL, MAX_BYTES, Stream, proof, request


STAMP = 1_800_000_000
TICKET = "a1" * 16
DATA = "m=application 9 UDP/DTLS/SCTP webrtc-datachannel"
SDP = f"v=0\r\n{DATA}\r\na=sctp-port:5000\r\n"


class OwnerTests(unittest.TestCase):
    def setUp(self):
        # 테스트 키는 메모리에서만 만들고 실제 기기의 키 파일은 열지 않아요.
        owner = Ed25519PrivateKey.generate()
        self.key = owner.public_key()
        signature = owner.sign(proof(TICKET, STAMP, SDP)).hex()
        self.offer = dict(id=TICKET, stamp=STAMP, sdp=SDP, signature=signature)

    def test_fresh_offer_accepted_once_including_clock_tolerance(self):
        for skew in (-75, 0, 75):
            with self.subTest(skew=skew):
                seen = {}
                authorize(self.offer, self.key, seen, STAMP + skew)
                self.assertGreater(seen[TICKET], STAMP + skew)
                with self.assertRaises(ValueError):
                    authorize(self.offer, self.key, seen, STAMP + skew)
        for skew in (-76, 76):
            with self.assertRaises(ValueError):
                authorize(self.offer, self.key, {}, STAMP + skew)

    def test_wrong_owner_and_modified_signed_fields_leave_ticket_unused(self):
        seen = {}
        with self.assertRaises(ValueError):
            authorize(self.offer, object(), seen, STAMP)
        with self.assertRaises(InvalidSignature):
            authorize(self.offer, Ed25519PrivateKey.generate().public_key(), seen, STAMP)
        for change in (
            {"stamp": STAMP + 1}, {"id": "b2" * 16}, {"sdp": SDP + "a=mid:1\r\n"},
            {"signature": "00" * 64},
        ):
            with self.subTest(field=next(iter(change))), self.assertRaises(InvalidSignature):
                authorize({**self.offer, **change}, self.key, seen, STAMP)
        self.assertFalse(seen)
        authorize(self.offer, self.key, seen, STAMP)

    def test_only_one_data_media_section_with_bounded_fields(self):
        for sdp in (
            "", "v=0\n", "m=audio 9 RTP/AVP 0\n", SDP + "m=video 9 RTP/AVP 96\n",
            SDP + DATA, DATA.replace("UDP/DTLS/SCTP", "RTP/AVP"), SDP + "x" * 44000,
        ):
            with self.assertRaises(ValueError):
                proof(TICKET, STAMP, sdp)
        for ticket, stamp in (("x" * 32, STAMP), ("ab", STAMP), (TICKET, True), (TICKET, "1")):
            with self.assertRaises(ValueError):
                proof(ticket, stamp, SDP)

    @patch("tele.ssh_link.requests.post")
    def test_signaling_is_https_only_and_never_follows_redirects(self, post):
        with self.assertRaises(ValueError):
            request("http://example.invalid", "test", "ssh-claim")
        post.assert_not_called()
        post.return_value.status_code = 302
        with self.assertRaises(ConnectionError):
            request("https://example.invalid/", "test", "ssh-claim")
        post.assert_called_once()
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        post.return_value.json.assert_not_called()


def channel(**changes):
    settings = dict(label=LABEL, ordered=True, maxPacketLifeTime=None, maxRetransmits=None,
                    readyState="open", bufferedAmount=0)
    result = Mock(**{**settings, **changes})
    result.handlers = {}
    result.on.side_effect = result.handlers.__setitem__
    return result


class StreamTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.channel = channel()
        self.stream = Stream(self.channel)
        self.writer = Mock(drain=AsyncMock())
        self.reader = asyncio.StreamReader()

    async def run_stream(self):
        await asyncio.wait_for(self.stream.run(self.reader, self.writer), timeout=2)
        self.writer.close.assert_called_once()
        self.channel.close.assert_called_once()

    async def test_ordered_bytes_in_both_directions_and_normal_eof(self):
        receive = self.channel.handlers["message"]
        receive(b"first")
        receive(b"second")
        self.reader.feed_data(b"A" * 16384 + b"B")
        self.reader.feed_eof()
        await self.run_stream()
        self.assertEqual(self.writer.write.call_args_list, [call(b"first"), call(b"second")])
        self.assertEqual(self.writer.drain.await_count, 2)
        self.assertEqual(self.stream.buffered, 0)
        self.assertEqual(self.channel.send.call_args_list, [call(b"A" * 16384), call(b"B")])

    async def test_backpressure_defers_send_and_close_interrupts_idle_reads(self):
        self.channel.bufferedAmount = MAX_BYTES + 1
        self.assertEqual(self.channel.bufferedAmountLowThreshold, MAX_BYTES // 2)
        waiting = asyncio.Event()
        self.reader = AsyncMock()

        async def read(_):
            if not waiting.is_set():
                waiting.set()
                return b"pending"
            await asyncio.Event().wait()

        self.reader.read.side_effect = read
        self.channel.send.side_effect = lambda _: self.channel.handlers["close"]()
        task = asyncio.create_task(self.run_stream())
        await asyncio.wait_for(waiting.wait(), 1)
        self.channel.send.assert_not_called()
        self.channel.bufferedAmount = 0
        self.channel.handlers["bufferedamountlow"]()
        await task
        self.channel.send.assert_called_once_with(b"pending")

    async def test_windows_reset_releases_both_ends(self):
        self.reader.set_exception(ConnectionResetError())
        await self.run_stream()
        self.channel.send.assert_not_called()

    async def test_broken_pipe_releases_both_ends(self):
        self.writer.drain.side_effect = BrokenPipeError()
        self.stream.receive(b"last")
        await self.run_stream()

    async def test_send_racing_channel_close_ignores_expected_state_error(self):
        def close_during_send(_):
            self.channel.readyState = "closing"
            raise InvalidStateError

        self.channel.send.side_effect = close_during_send
        self.reader.feed_data(b"last")
        await self.run_stream()

    async def test_unexpected_state_error_still_propagates_after_cleanup(self):
        self.channel.send.side_effect = InvalidStateError
        self.reader.feed_data(b"unexpected")
        with self.assertRaises(InvalidStateError):
            await self.run_stream()
        self.writer.close.assert_called_once()
        self.channel.close.assert_called_once()

    def test_rejects_invalid_or_unbounded_input(self):
        for invalid in ("text", b"", b"x" * 16385):
            stream = Stream(channel())
            stream.receive(invalid)
            self.assertTrue(stream.ended.is_set())
            self.assertTrue(stream.incoming.empty())
        for size, count in ((1, 512), (16384, 4 * MAX_BYTES // 16384)):
            stream = Stream(channel())
            data = b"x" * size
            for _ in range(count):
                stream.receive(data)
            self.assertFalse(stream.ended.is_set())
            stream.receive(data)
            self.assertTrue(stream.ended.is_set())
            self.assertEqual(stream.buffered, size * count)
            self.assertEqual(stream.incoming.qsize(), count)

    @patch("tele.maintenance.asyncio.open_connection", new_callable=AsyncMock)
    @patch("tele.maintenance.RTCPeerConnection")
    async def test_only_one_reliable_channel_opens_the_local_ssh_service(self, peer, connect):
        pc = peer.return_value
        pc.setRemoteDescription = AsyncMock()
        pc.createAnswer = AsyncMock()
        pc.setLocalDescription = AsyncMock()
        pc.close = AsyncMock()
        pc.localDescription.sdp = "test-answer"
        pc.on.side_effect = lambda event: lambda handler: setattr(pc, event, handler)
        rejected = [channel(label="other"), channel(ordered=False),
                    channel(maxPacketLifeTime=500), channel(maxRetransmits=1)]
        duplicate = channel()
        selected = channel()

        async def answer(*args, **kwargs):
            for item in [*rejected, selected, duplicate]:
                pc.datachannel(item)

        self.reader.feed_eof()
        connect.return_value = (self.reader, self.writer)
        api = AsyncMock(side_effect=answer)
        await asyncio.wait_for(serve({"sdp": SDP, "id": TICKET}, api), 2)
        api.assert_awaited_once_with("ssh-answer", id=TICKET, sdp="test-answer")
        connect.assert_awaited_once_with("127.0.0.1", 22)
        for item in [*rejected, duplicate]:
            item.close.assert_called_once()
            item.on.assert_not_called()
        selected.close.assert_called_once()
        pc.close.assert_awaited_once()
