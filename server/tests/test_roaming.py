"""Network transitions without contacting Sites, STUN or a real SSH server."""

import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import requests
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from tele import maintenance
from tele.remote import Remote
from tele.ssh_link import LABEL, Stream, stream_ready


class CallWaitingTests(unittest.TestCase):
    def setUp(self):
        services = Mock(env={"TELE_SITE": "https://example.invalid", "TELE_DEVICE_TOKEN": "test"})
        with patch("tele.remote.threading.Thread.start"):
            self.remote = Remote(Mock(), services, Mock(), Mock(), Mock())
        self.wait = self.remote.stopped.wait = Mock()
        self.remote.call = AsyncMock()
        self.post = self.enterContext(patch("tele.remote.requests.post"))

    def test_pending_consent_survives_glitch_and_accepts_one_offer(self):
        offer = {"sdp": "example"}
        self.post.side_effect = [
            requests.ConnectionError(), requests.Timeout(), Mock(status_code=503),
            Mock(status_code=200, **{"json.return_value": {"waiting": True}}),
            Mock(status_code=200, **{"json.return_value": offer}),
        ]
        self.remote.run()
        self.assertEqual(self.wait.call_args_list, [call(2), call(4), call(8), call(2)])
        self.remote.call.assert_awaited_once_with(offer)
        self.assertTrue(all(c.kwargs["json"] == {"action": "claim"} for c in self.post.call_args_list))
        self.assertEqual(self.remote.notice.call_args_list[0], self.remote.notice.call_args_list[2])

    def test_no_retry_on_authentication_or_tls_failure(self):
        for error in (Mock(status_code=403), requests.exceptions.SSLError()):
            self.post.side_effect = [error]
            self.remote.run()
        self.assertEqual(self.post.call_count, 2)
        self.wait.assert_not_called()
        self.remote.call.assert_not_awaited()

    def test_leaving_while_waiting_disarms_recovery(self):
        self.post.side_effect = requests.ConnectionError()
        self.wait.side_effect = lambda _: self.remote.close()
        self.remote.run()
        self.post.assert_called_once()
        self.remote.call.assert_not_awaited()
        self.remote.camera.close.assert_called_once()

    def test_outage_does_not_extend_the_consent_window(self):
        self.post.side_effect = [
            requests.Timeout(), Mock(status_code=200, **{"json.return_value": {"sdp": "late"}}),
        ]
        with patch("tele.remote.time") as clock:
            clock.monotonic.side_effect = [0, 0, 2, 4, 300]
            self.remote.run()
        self.remote.call.assert_not_awaited()
        self.assertIn("지났어요", self.remote.notice.call_args.args[0])

    def test_answer_failure_never_reuses_consent(self):
        self.post.return_value.status_code = 200
        self.post.return_value.json.return_value = {"sdp": "example"}
        self.remote.call.side_effect = requests.Timeout()
        self.remote.run()
        self.post.assert_called_once()
        self.remote.call.assert_awaited_once()
        self.wait.assert_not_called()


class RoamingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pc = Mock()
        self.pc.on.side_effect = lambda event: lambda handler: setattr(self.pc, event, handler)

    def transition(self, state):
        self.pc.connectionState = state
        self.pc.connectionstatechange()

    async def test_ice_failure_ends_idle_ssh_even_if_channel_stays_open(self):
        writer = Mock(drain=AsyncMock())
        stream = Stream(Mock())
        ready = stream_ready(self.pc)
        ready.set_result(stream)
        tunnel = asyncio.create_task(stream.run(asyncio.StreamReader(), writer))
        await asyncio.sleep(0)
        for state in ("disconnected", "connected"):
            self.transition(state)
            self.assertFalse(stream.ended.is_set())
        self.transition("failed")
        await asyncio.wait_for(tunnel, 2)
        writer.close.assert_called_once()
        stream.channel.close.assert_called_once()

    async def test_failed_setup_releases_slot_without_opening_ssh(self):
        self.pc.setRemoteDescription = AsyncMock()
        self.pc.setLocalDescription = AsyncMock()
        self.pc.createAnswer = AsyncMock()
        self.pc.close = AsyncMock()

        async def answer(*args, **kwargs):
            self.transition("failed")
            self.transition("closed")

        with (
            patch("tele.maintenance.RTCPeerConnection", return_value=self.pc),
            patch("tele.maintenance.asyncio.open_connection") as connect,
        ):
            await asyncio.wait_for(maintenance.serve({"id": "test", "sdp": "example"}, answer), 2)
        connect.assert_not_called()
        self.pc.close.assert_awaited_once()

    async def test_new_negotiation_uses_new_addresses_and_passes_bytes_both_ways(self):
        for addr in ("127.0.0.1", "127.0.0.2"):
            with self.subTest(addr=addr):
                await self.loopback(addr)

    async def loopback(self, addr):
        def peer():
            return RTCPeerConnection(RTCConfiguration(iceServers=[]))

        client = peer()
        channel = client.createDataChannel(LABEL)
        output = asyncio.Queue()
        channel.on("message", output.put_nowait)
        source = asyncio.StreamReader()
        writer = Mock(drain=AsyncMock())
        writer.write.side_effect = source.feed_data
        hosts = set()

        async def answer(_, id, sdp):
            hosts.update(line.split()[4] for line in sdp.splitlines() if line.startswith("a=candidate:"))
            await client.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="answer"))

        # 외부망과 SSH 대신 서로 다른 루프백 주소와 메모리 소켓만 사용해요.
        with (
            patch("aioice.ice.get_host_addresses", return_value=[addr]),
            patch("tele.maintenance.RTCPeerConnection", side_effect=lambda _: peer()),
            patch("tele.maintenance.asyncio.open_connection", return_value=(source, writer)),
        ):
            try:
                await client.setLocalDescription(await client.createOffer())
                channel.on("open", lambda: channel.send(b"sample"))
                offer = {"id": "test", "sdp": client.localDescription.sdp}
                task = asyncio.create_task(maintenance.serve(offer, answer))
                try:
                    self.assertEqual(await asyncio.wait_for(output.get(), 5), b"sample")
                    self.assertEqual(hosts, {addr})
                finally:
                    source.feed_eof()
                    await asyncio.wait_for(task, 5)
            finally:
                await client.close()

    async def test_poll_delay_stays_below_the_offer_lifetime_and_resets(self):
        env = {"TELE_SITE": "https://example.invalid", "TELE_DEVICE_TOKEN": "test"}
        with (
            patch("tele.maintenance.os.umask"),
            patch("tele.maintenance.dotenv_values", return_value=env),
            patch("tele.maintenance.ROOT"),
            patch("tele.maintenance.load_ssh_public_key"),
            patch("tele.maintenance.asyncio.to_thread", side_effect=[ConnectionError()] * 4 + [{"waiting": True}]) as api,
            patch("tele.maintenance.asyncio.sleep", side_effect=[None] * 4 + [asyncio.CancelledError()]) as sleep,
            self.assertLogs(maintenance.LOG, "WARNING"),
            self.assertRaises(asyncio.CancelledError),
        ):
            await maintenance.main()
        self.assertEqual(sleep.await_args_list, [call(4), call(8), call(16), call(16), call(8)])
        self.assertTrue(all(c.args[-1] == "ssh-claim" for c in api.await_args_list))
