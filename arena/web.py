"""Async HTTP and WebSocket transport. All match decisions live in Store."""

import argparse
import asyncio
import logging
import secrets
import sqlite3
from contextlib import suppress
from pathlib import Path

from aiohttp import web

from .simulate import compare
from .store import Rejected, Store

ROOT = Path(__file__).resolve().parent.parent
COOKIE = "tenfold_session"
LOG = logging.getLogger(__name__)


@web.middleware
async def boundary(request, handler):
    try:
        origin = request.headers.get("Origin")
        if origin and origin != f"{request.scheme}://{request.host}":
            raise Rejected("Cross-origin requests are disabled.", 403)
        if request.method == "POST" and (
            request.headers.get("X-Tenfold") != "1" or request.content_type != "application/json"
        ):
            raise Rejected("A JSON request from Tenfold is required.", 403)
        response = await handler(request)
    except Rejected as exc:
        return web.json_response({"error": str(exc)}, status=exc.status)
    except sqlite3.OperationalError:
        LOG.exception("Database unavailable")
        return web.json_response({"error": "Please retry in a moment."}, status=503)
    if not response.prepared:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
    return response


async def read_body(request):
    try:
        body = await request.json()
    except (ValueError, UnicodeError) as exc:
        raise Rejected("Invalid JSON.", 400) from exc
    if not isinstance(body, dict):
        raise Rejected("Expected a JSON object.", 400)
    return body


def create_app(db_path: Path, *, invite: str | None = None) -> web.Application:
    # Membership lasts for this private server run. The profile cookie is
    # separate, so rotating the invite preserves the player's identity.
    admission = secrets.token_urlsafe(32)

    @web.middleware
    async def membership(request, handler):
        protected = request.path.startswith("/api/") or request.path == "/ws"
        if invite and protected and request.path != "/api/enter":
            provided = request.cookies.get("tenfold_member", "")
            if not secrets.compare_digest(provided.encode(), admission.encode()):
                return web.json_response(
                    {"invite_required": True, "error": "Enter the community invite code."},
                    status=401,
                )
        return await handler(request)

    async def enter(request):
        code = (await read_body(request)).get("code")
        if (
            not invite
            or not isinstance(code, str)
            or not secrets.compare_digest(code.encode(), invite.encode())
        ):
            raise Rejected("Check your invite code and try again.", 403)
        response = web.json_response({"admitted": True})
        response.set_cookie(
            "tenfold_member", admission, httponly=True, samesite="Strict", secure=request.secure
        )
        return response

    app = web.Application(middlewares=[boundary, membership], client_max_size=4096)
    store = Store(db_path)
    signals: dict[web.WebSocketResponse, asyncio.Event] = {}
    simulation_slot = asyncio.Semaphore(1)
    revision = store.tick()

    async def state(request):
        token = request.cookies.get(COOKIE, "")
        try:
            snapshot = await asyncio.to_thread(store.state, token)
        except Rejected:
            token = await asyncio.to_thread(store.register)
            snapshot = await asyncio.to_thread(store.state, token)
        response = web.json_response(snapshot)
        if request.cookies.get(COOKIE) != token:
            response.set_cookie(
                COOKIE,
                token,
                httponly=True,
                samesite="Strict",
                secure=request.secure,
                max_age=365 * 86400,
            )
        return response

    async def change(request):
        token = request.cookies.get(COOKIE, "")
        body = await read_body(request)
        await asyncio.to_thread(store.change, token, request.match_info["action"], body)
        return web.json_response(await asyncio.to_thread(store.state, token))

    async def simulate(request):
        body = await read_body(request)
        count, seed, rate = body.get("players"), body.get("seed"), body.get("rate")
        if type(count) is not int or not 10 <= count <= 5000 or count % 10:
            raise Rejected("Choose 10–5000 players in multiples of 10.", 400)
        if type(seed) is not int or not 0 <= seed <= 999999:
            raise Rejected("Choose an integer seed between 0 and 999999.", 400)
        if type(rate) not in (int, float) or not 0.1 <= rate <= 10:
            raise Rejected("Choose 0.1 to 10 arrivals per second.", 400)
        if simulation_slot.locked():
            raise Rejected("A simulation is running. Try again in a moment.", 429)
        async with simulation_slot:
            return web.json_response(await asyncio.to_thread(compare, count, seed, rate))

    async def websocket(request):
        snapshot = await asyncio.to_thread(store.state, request.cookies.get(COOKIE, ""))
        initial_revision = snapshot["revision"]
        del snapshot
        socket = web.WebSocketResponse(heartbeat=15, max_msg_size=1024)
        await socket.prepare(request)
        changed = signals[socket] = asyncio.Event()

        async def notify():
            # Only one pending signal per client. Slow readers can skip revisions
            # because they always recover a complete snapshot over HTTP.
            sent = -1
            while True:
                changed.clear()
                latest = max(revision, initial_revision)
                if latest > sent:
                    await socket.send_json({"revision": latest})
                    sent = latest
                await changed.wait()

        sender = asyncio.create_task(notify())
        try:
            async for _ in socket:
                await socket.close(code=1008, message=b"Read-only notifications")
        finally:
            signals.pop(socket, None)
            sender.cancel()
            with suppress(asyncio.CancelledError, ConnectionError):
                await sender
        return socket

    async def ticker():
        nonlocal revision
        while True:
            await asyncio.sleep(0.3)
            try:
                latest = await asyncio.to_thread(store.tick)
            except sqlite3.OperationalError:
                LOG.exception("Database unavailable during matchmaking")
                continue
            if latest > revision:
                revision = latest
                for event in signals.values():
                    event.set()

    async def background(_app):
        task = asyncio.create_task(ticker())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def disconnect(_app):
        await asyncio.gather(*(s.close(code=1001) for s in list(signals)))

    async def index(_request):
        return web.FileResponse(ROOT / "static" / "index.html")

    app.cleanup_ctx.append(background)
    app.on_shutdown.append(disconnect)
    app.router.add_get("/", index)
    app.router.add_static("/static", ROOT / "static")
    app.router.add_get("/api/state", state)
    app.router.add_get("/ws", websocket)
    app.router.add_post("/api/enter", enter)
    app.router.add_post("/api/simulate", simulate)
    app.router.add_post("/api/{action}", change)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tenfold matchmaker")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--host", default="127.0.0.1", help="Explicit bind address for a trusted network"
    )
    parser.add_argument(
        "--private", action="store_true", help="Require a new community invite code"
    )
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "arena.sqlite3")
    args = parser.parse_args()
    invite = None
    if args.private or args.host not in ("127.0.0.1", "localhost", "::1"):
        invite = secrets.token_urlsafe(12)
        print(f"Community invite for this server run: {invite}", flush=True)
    web.run_app(create_app(args.db, invite=invite), host=args.host, port=args.port)
