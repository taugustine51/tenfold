"""SQLite owns player identity, queue seats, ready checks and results."""

import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .matching import ROLES, Ticket, balance, select_group

READY_SECONDS = 30
LIVE_SECONDS = 2 * 60 * 60
PROFILE = "id, name, rating, role, avatar"
BOT_NAMES = ("Luna", "Echo", "Koda", "Miso", "Orbit", "Ace", "Pixel", "Juno", "Flint")
BOT_OFFSETS = (-85, 70, 12, -34, 52, 95, -9, -61, -27)


class Rejected(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def identity(db, token):
    player = db.execute(
        f"SELECT {PROFILE} FROM players WHERE session_hash = ?", (digest(token),)
    ).fetchone()
    if not player:
        raise Rejected("Session expired. Refresh the page.", 401)
    return dict(player)


def bots(human):
    for i, (name, delta) in enumerate(zip(BOT_NAMES, BOT_OFFSETS)):
        yield {
            "id": f"bot-{i}",
            "name": name,
            "rating": max(100, min(3000, human["rating"] + delta)),
            "role": ROLES[i % len(ROLES)],
            "avatar": (i + 1) % 9,
        }


def waiting(db):
    return [
        dict(row)
        for row in db.execute(f"""
        SELECT {PROFILE}, s.joined_at FROM seats s JOIN players p ON p.id = s.player_id
        WHERE s.match_id IS NULL ORDER BY s.joined_at, s.rowid
    """)
    ]


def create_match(db, people, group, now, demo=False):
    match_id = secrets.token_hex(8)
    db.execute(
        """
        INSERT INTO matches(id, host, demo, status, created_at, deadline)
        VALUES (?, ?, ?, 'ready', ?, ?)
    """,
        (match_id, group[0].id, demo, now, now + READY_SECONDS),
    )
    for team, members in zip("AB", balance(group)):
        for p in members:
            person = people[p.id]
            bot = p.id.startswith("bot-")
            db.execute(
                "INSERT INTO roster VALUES (?,?,?,?,?,?,?,?)",
                (match_id, p.id, person["name"], p.rating, p.role, person["avatar"], team, bot),
            )
            if not bot:
                cursor = db.execute(
                    """
                    UPDATE seats SET match_id = ? WHERE player_id = ? AND match_id IS NULL
                """,
                    (match_id, p.id),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError("Match allocation lost a seat")


def allocate(db, now):
    people = {p["id"]: p for p in waiting(db)}
    queue = [Ticket(p["id"], p["rating"], p["role"], p["joined_at"]) for p in people.values()]
    while group := select_group(queue, now):
        create_match(db, people, group, now)
        reserved = {p.id for p in group}
        queue = [p for p in queue if p.id not in reserved]


def cancel(db, match, now, declined_by=None):
    mid = match["id"]
    if match["status"] == "ready" and not match["demo"]:
        if declined_by is not None:
            db.execute("DELETE FROM seats WHERE player_id = ?", (declined_by,))
        else:  # Timed out. Only players who accepted should wait again.
            db.execute(
                """
                DELETE FROM seats WHERE match_id = ? AND player_id IN
                (SELECT id FROM roster WHERE match_id = ? AND accepted = 0)
            """,
                (mid, mid),
            )
        db.execute("UPDATE seats SET match_id = NULL WHERE match_id = ?", (mid,))
    else:
        db.execute("DELETE FROM seats WHERE match_id = ?", (mid,))
    db.execute(
        """
        UPDATE matches SET status = 'cancelled', deadline = NULL, finished_at = ? WHERE id = ?
    """,
        (now, mid),
    )


def edit_profile(db, pid, body):
    name, rating = body.get("name"), body.get("rating")
    role, avatar = body.get("role"), body.get("avatar")
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{2,20}", name):
        raise Rejected("Use 2–20 letters, numbers, underscores or hyphens.", 400)
    if type(rating) is not int or not 100 <= rating <= 3000:
        raise Rejected("Enter a whole-number rating from 100 to 3000.", 400)
    if role not in ROLES or type(avatar) is not int or not 0 <= avatar < 9:
        raise Rejected("Choose a valid role and avatar.", 400)
    try:
        db.execute(
            "UPDATE players SET name=?, rating=?, role=?, avatar=? WHERE id=?",
            (name, rating, role, avatar, pid),
        )
    except sqlite3.IntegrityError as exc:
        raise Rejected("That player name is taken.") from exc


def decide(db, pid, action, body, now):
    mid = body.get("match_id")
    if not isinstance(mid, str):
        raise Rejected("A match ID is required.", 400)
    match = db.execute(
        """
        SELECT m.* FROM matches m JOIN roster r ON m.id = r.match_id
        WHERE m.id = ? AND r.id = ?
    """,
        (mid, pid),
    ).fetchone()
    if not match:
        raise Rejected("You are not in this match.", 403)
    status = match["status"]
    if match["deadline"] is not None and now >= match["deadline"]:
        raise Rejected("The deadline has passed.")
    if action == "ready":
        accept = body.get("accept")
        if type(accept) is not bool:
            raise Rejected("Choose accept or decline.", 400)
        if status == "live" and accept:
            return
        if status != "ready":
            raise Rejected("This ready check has closed.")
        if not accept:
            cancel(db, match, now, declined_by=pid)
            return
        db.execute(
            "UPDATE roster SET accepted=1 WHERE match_id=? AND id=? AND accepted=0", (mid, pid)
        )
        if not db.execute(
            "SELECT 1 FROM roster WHERE match_id=? AND accepted=0", (mid,)
        ).fetchone():
            db.execute(
                "UPDATE matches SET status='live', deadline=? WHERE id=?", (now + LIVE_SECONDS, mid)
            )
        return

    if pid != match["host"]:
        raise Rejected("Only the lobby host can close this match.", 403)
    if action == "result" and status == "finished" and match["winner"] == body.get("winner"):
        return
    if status != "live":
        raise Rejected("The match is not live.")
    if action == "cancel":
        cancel(db, match, now)
        return
    winner = body.get("winner")
    if winner not in ("A", "B"):
        raise Rejected("Choose a winning team.", 400)
    db.execute(
        """
        UPDATE matches SET status='finished', winner=?, finished_at=?, deadline=NULL WHERE id=?
    """,
        (winner, now, mid),
    )
    db.execute("DELETE FROM seats WHERE match_id=?", (mid,))


def with_rosters(db, matches):
    """Fetch all visible rosters together, including up to 50 historical matches."""
    if not matches:
        return []
    by_id = {m["id"]: dict(m, demo=bool(m["demo"]), players=[]) for m in matches}
    placeholders = ",".join("?" for _ in by_id)
    for row in db.execute(
        f"""
        SELECT match_id, {PROFILE}, team, accepted FROM roster
        WHERE match_id IN ({placeholders}) ORDER BY match_id, team, rowid
    """,
        tuple(by_id),
    ):
        player = dict(row, accepted=bool(row["accepted"]))
        by_id[player.pop("match_id")]["players"].append(player)
    return list(by_id.values())


class Store:
    def __init__(self, path: Path, clock=time.time):
        self.path = path
        self.clock = clock
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            # Acquire the write reservation BEFORE reading seats. A second
            # process waits, then picks from the already updated queue.
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            if write and db.total_changes:
                db.execute("UPDATE version SET revision=revision+1")
            db.commit()
        finally:
            db.close()  # Uncommitted writes roll back on exception.

    def register(self):
        token = secrets.token_urlsafe(32)
        with self.connection(write=True) as db:
            name = "Nova" + str(secrets.randbelow(9000) + 1000)
            while db.execute("SELECT 1 FROM players WHERE name=?", (name,)).fetchone():
                name = "Nova" + secrets.token_hex(6)
            db.execute(
                "INSERT INTO players VALUES (?,?,?,1500,'Flex',0)",
                (secrets.token_hex(12), digest(token), name),
            )
        return token

    def change(self, token, action, body):
        with self.connection(write=True) as db:
            now = self.clock()
            player = identity(db, token)
            pid = player["id"]
            seat = db.execute("SELECT match_id FROM seats WHERE player_id=?", (pid,)).fetchone()
            if action == "join":
                if seat:
                    return  # Safe retry, even if the 10th join already made a match.
                db.execute("INSERT INTO seats VALUES (?,?,NULL)", (pid, now))
            elif action == "leave":
                db.execute("DELETE FROM seats WHERE player_id=? AND match_id IS NULL", (pid,))
            elif action == "profile":
                if seat:
                    raise Rejected("Leave the queue or finish the match before editing.")
                edit_profile(db, pid, body)
                return
            elif action == "demo":
                if seat:
                    raise Rejected("Leave your current queue or match before starting a demo.")
                db.execute("INSERT INTO seats VALUES (?,?,NULL)", (pid, now))
                people = {p["id"]: p for p in [player, *bots(player)]}
                group = [Ticket(p["id"], p["rating"], p["role"], now) for p in people.values()]
                create_match(db, people, group, now, demo=True)
                return
            elif action in ("ready", "result", "cancel"):
                decide(db, pid, action, body, now)
            else:
                raise Rejected("Unknown action.", 404)
            allocate(db, now)

    def tick(self):
        # One transaction handles expirations, requeues and newly eligible groups.
        with self.connection(write=True) as db:
            now = self.clock()
            for match in db.execute("SELECT * FROM matches WHERE deadline <= ?", (now,)).fetchall():
                cancel(db, match, now)
            if db.execute("SELECT count(*) FROM seats WHERE match_id IS NULL").fetchone()[0] >= 10:
                allocate(db, now)
            return db.execute("SELECT revision FROM version").fetchone()[0] + int(
                db.total_changes > 0
            )

    def state(self, token):
        with self.connection() as db:
            player = identity(db, token)
            pid = player["id"]
            active = db.execute(
                """
                SELECT m.* FROM matches m JOIN seats s ON m.id=s.match_id WHERE s.player_id=?
            """,
                (pid,),
            ).fetchone()
            history = db.execute(
                """
                SELECT m.* FROM roster r JOIN matches m ON m.id=r.match_id
                WHERE r.id=? AND m.status='finished' ORDER BY m.finished_at DESC, m.rowid DESC LIMIT 50
            """,
                (pid,),
            ).fetchall()
            matches = with_rosters(db, [active, *history] if active else history)
            return {
                "me": player,
                "revision": db.execute("SELECT revision FROM version").fetchone()[0],
                "now": self.clock(),
                "queue": waiting(db),
                "match": matches.pop(0) if active else None,
                "history": matches,
            }
