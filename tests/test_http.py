"""Exercise the HTTP and WebSocket boundary with independent browser sessions."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from aiohttp import CookieJar
from aiohttp.test_utils import TestClient, TestServer

from arena.web import create_app


class BrowserTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = TestServer(create_app(Path(tmp.name) / "test.sqlite"))
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)

    async def browser(self):
        # Allow the test server's numeric loopback address to set cookies.
        client = TestClient(self.server, cookie_jar=CookieJar(unsafe=True))
        self.addAsyncCleanup(client.close)
        await self.state(client)
        return client

    async def state(self, client):
        async with client.get("/api/state") as response:
            self.assertEqual(response.status, 200)
            return await response.json()

    async def post(self, client, action, *, rejected=False, **body):
        async with client.post(f"/api/{action}", json=body, headers={"X-Tenfold": "1"}) as response:
            data = await response.json()
            if rejected:
                self.assertTrue(400 <= response.status < 500, data)
                self.assertTrue(data["error"])
            else:
                self.assertEqual(response.status, 200, data)
            return data

    async def test_profile_validation_and_request_header(self):
        one, two = await self.browser(), await self.browser()
        profile = {"name": "Rook_01", "rating": 1720, "role": "Sentinel", "avatar": 3}
        saved = await self.post(one, "profile", **profile)
        for key, value in profile.items():
            self.assertEqual(saved["me"][key], value)
        await self.post(two, "profile", rejected=True, **profile)
        for change in ({"rating": 3001}, {"role": "Unknown"}, {"avatar": -1}, {"name": "<script>"}):
            with self.subTest(change=change):
                await self.post(one, "profile", rejected=True, **(profile | change))
        async with one.post("/api/join", json={}) as response:
            self.assertTrue(400 <= response.status < 500)
        state = await self.state(one)
        self.assertEqual(state["me"], saved["me"])
        self.assertEqual(state["queue"], [])

    async def test_join_retries_notify_another_browser_exactly_one_seat(self):
        player, observer = await self.browser(), await self.browser()
        ws = await observer.ws_connect("/ws")
        initial = (await ws.receive_json(timeout=3))["revision"]
        await asyncio.gather(*(self.post(player, "join") for _ in range(6)))
        self.assertGreater((await ws.receive_json(timeout=3))["revision"], initial)
        waiting = (await self.state(observer))["queue"]
        player_id = (await self.state(player))["me"]["id"]
        self.assertEqual([p["id"] for p in waiting], [player_id])
        await self.post(player, "leave")
        self.assertEqual((await self.state(observer))["queue"], [])
        await ws.close()

    async def test_ten_players_reconnect_authority_and_history(self):
        clients = [await self.browser() for _ in range(10)]
        by_id = {}
        for i, client in enumerate(clients):
            state = await self.post(
                client,
                "profile",
                name=f"Player{i}",
                rating=1500 + i,
                role="Flex",
                avatar=i % 9,
            )
            by_id[state["me"]["id"]] = client
        watch = await clients[0].ws_connect("/ws")
        await watch.close()  # This player misses the match-created notification.
        await asyncio.gather(*(self.post(c, "join") for c in clients))
        async with asyncio.timeout(5):
            while not (match := (await self.state(clients[1]))["match"]):
                await asyncio.sleep(0.05)
        self.assertEqual(match["status"], "ready")
        self.assertFalse(match["demo"])
        self.assertCountEqual([p["id"] for p in match["players"]], list(by_id))
        self.assertCountEqual([p["team"] for p in match["players"]], list("AAAAABBBBB"))
        match_id = match["id"]
        host = by_id[match["host"]]
        guest = next(c for c in clients if c is not host)
        outsider = await self.browser()
        await self.post(outsider, "ready", match_id=match_id, accept=True, rejected=True)
        await self.post(host, "result", match_id=match_id, winner="B", rejected=True)
        await asyncio.gather(
            *(self.post(c, "ready", match_id=match_id, accept=True) for c in clients[1:])
        )

        watch = await clients[0].ws_connect("/ws")
        revision = (await watch.receive_json(timeout=3))["revision"]
        recovered = await self.state(clients[0])
        self.assertGreaterEqual(recovered["revision"], revision)
        self.assertEqual(recovered["match"]["id"], match_id)
        self.assertEqual(sum(p["accepted"] for p in recovered["match"]["players"]), 9)
        await self.post(clients[0], "ready", match_id=match_id, accept=True)
        self.assertEqual((await self.state(guest))["match"]["status"], "live")
        await self.post(guest, "result", match_id=match_id, winner="A", rejected=True)
        await self.post(host, "result", match_id=match_id, winner="B")
        for client in clients:
            final = await self.state(client)
            self.assertIsNone(final["match"])
            results = [(m["id"], m["winner"]) for m in final["history"]]
            self.assertEqual(results, [(match_id, "B")])
        await watch.close()

    async def test_demo_does_not_consume_a_real_queue_seat(self):
        player, waiting = await self.browser(), await self.browser()
        queued = await self.post(waiting, "join")
        match = (await self.post(player, "demo"))["match"]
        self.assertTrue(match["demo"])
        self.assertEqual(sum(p["accepted"] for p in match["players"]), 9)
        await self.post(player, "ready", match_id=match["id"], accept=True)
        final = await self.post(player, "result", match_id=match["id"], winner="A")
        self.assertTrue(final["history"][0]["demo"])
        other = await self.state(waiting)
        self.assertIsNone(other["match"])
        self.assertEqual(other["history"], [])
        self.assertEqual([p["id"] for p in other["queue"]], [queued["me"]["id"]])

    async def test_invite_required_for_state_mutations_and_socket(self):
        with tempfile.TemporaryDirectory() as folder:
            server = TestServer(create_app(Path(folder) / "private.sqlite", invite="test-only"))
            async with TestClient(server, cookie_jar=CookieJar(unsafe=True)) as client:
                async with client.get("/api/state") as response:
                    self.assertEqual(response.status, 401)
                    self.assertTrue((await response.json())["invite_required"])
                async with client.get("/ws") as response:
                    self.assertEqual(response.status, 401)
                await self.post(client, "join", rejected=True)
                await self.post(client, "enter", rejected=True, code="incorrect")
                await self.post(client, "enter", code="test-only")
                player = (await self.state(client))["me"]
                joined = await self.post(client, "join")
                self.assertEqual(joined["queue"][0]["id"], player["id"])
                async with client.ws_connect("/ws") as ws:
                    self.assertIn("revision", await ws.receive_json(timeout=3))

    async def test_simulator_checks_bounds_and_leaves_live_queue_unchanged(self):
        player = await self.browser()
        waiting = await self.post(player, "join")
        params = {"players": 100, "seed": 42, "rate": 1}
        for change in [{"players": 5001}, {"players": 15}, {"seed": -1}, {"rate": 0}]:
            await self.post(player, "simulate", rejected=True, **(params | change))
        data = await self.post(player, "simulate", **params)
        self.assertEqual(data["fifo"]["groups"], 10)
        self.assertEqual(data["adaptive"]["groups"], 10)
        self.assertEqual((await self.state(player))["revision"], waiting["revision"])

    async def test_cancel_then_late_messages_cannot_affect_a_new_match(self):
        player = await self.browser()
        mid = (await self.post(player, "demo"))["match"]["id"]
        await self.post(player, "ready", match_id=mid, accept=True)
        await self.post(player, "cancel", match_id=mid)
        new = (await self.post(player, "demo"))["match"]
        await self.post(player, "ready", match_id=mid, accept=False, rejected=True)
        await self.post(player, "result", match_id=mid, winner="A", rejected=True)
        now = await self.state(player)
        self.assertEqual(now["match"], new)
        self.assertEqual(now["history"], [])
