"""Run one match over loopback HTTP with two servers and a disposable database."""

import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from aiohttp import ClientSession, CookieJar
from aiohttp.test_utils import TestServer

from .web import create_app


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


async def state(client, server):
    async with client.get(server.make_url("/api/state")) as response:
        response.raise_for_status()
        return await response.json()


async def post(client, server, action, **fields):
    url = server.make_url(f"/api/{action}")
    async with client.post(url, json=fields, headers={"X-Tenfold": "1"}) as response:
        data = await response.json()
        check(response.status == 200, f"{action} failed ({response.status}): {data}")
        return data


async def replay():
    async with AsyncExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory())
        db = Path(directory) / "replay.sqlite3"
        servers = [await stack.enter_async_context(TestServer(create_app(db))) for _ in range(2)]
        # Each browser owns its cookies. Allow the loopback IP used by TestServer.
        clients = [
            await stack.enter_async_context(ClientSession(cookie_jar=CookieJar(unsafe=True)))
            for _ in range(10)
        ]

        async def snapshots():
            return await asyncio.gather(*(state(c, servers[i % 2]) for i, c in enumerate(clients)))

        ids = [s["me"]["id"] for s in await snapshots()]
        check(len(set(ids)) == 10, "Expected ten independent sessions")
        print("1. Opened 10 sessions on two local servers sharing one temporary database.")

        # Send both copies of every join concurrently to different servers.
        await asyncio.gather(*(post(c, s, "join") for c in clients for s in servers))
        views = await snapshots()
        match = views[0]["match"]
        check(match and match["status"] == "ready", "Missing ready check")
        check(
            all(s["match"] == match and not s["queue"] for s in views),
            "Clients disagree about the match or someone is still queued",
        )
        roster = match["players"]
        check(sorted(p["id"] for p in roster) == sorted(ids), "Wrong roster")
        check(sorted(p["team"] for p in roster) == list("AAAAABBBBB"), "Uneven teams")
        mid = match["id"]
        print(f"2. Sent 20 join requests. All 10 players see match {mid} with two teams of 5.")

        returning = clients[0]
        async with returning.ws_connect(servers[0].make_url("/ws")) as socket:
            before = (await socket.receive_json(timeout=3))["revision"]
        await asyncio.gather(
            *(
                post(c, servers[i % 2], "ready", match_id=mid, accept=True)
                for i, c in enumerate(clients[1:], start=1)
            )
        )
        print("3. Closed one WebSocket on server 1. The other 9 players accepted.")

        async with returning.ws_connect(servers[1].make_url("/ws")) as socket:
            after = (await socket.receive_json(timeout=3))["revision"]
            recovered = await state(returning, servers[1])
            lobby = recovered["match"]
            check(recovered["me"]["id"] == ids[0], "Session changed on reconnect")
            check(before < after <= recovered["revision"], "Stale reconnect notification")
            check(
                lobby and lobby["id"] == mid and lobby["status"] == "ready",
                "The original ready check was lost",
            )
            pending = [p["id"] for p in lobby["players"] if not p["accepted"]]
            check(pending == [ids[0]], "Expected only the returning player to be pending")
            print(f"4. Reconnected on server 2 and recovered match {mid} at 9/10 ready.")

            live = await post(returning, servers[0], "ready", match_id=mid, accept=True)
            started = live["match"]
            check(
                started and started["id"] == mid and started["status"] == "live",
                "Final acceptance did not start the original match",
            )
            check(all(p["accepted"] for p in started["players"]), "Missing acceptance")
            async with asyncio.timeout(5):
                while (await socket.receive_json())["revision"] < live["revision"]:
                    pass
            check(
                all(s["match"] == started for s in await snapshots()),
                "Players did not reach the same live lobby",
            )
            print("5. Accepted on server 1. Server 2 notified the client. All 10 see play begin.")

        host = clients[ids.index(match["host"])]
        await asyncio.gather(*(post(host, s, "result", match_id=mid, winner="A") for s in servers))
        for view in await snapshots():
            check(not view["match"] and not view["queue"], "A seat was left occupied")
            history = [(m["id"], m["winner"]) for m in view["history"]]
            check(history == [(mid, "A")], "Expected one Team A win in each history")
        print("6. The host reported twice. Each player has one result and no active seat.")


if __name__ == "__main__":
    asyncio.run(replay())
