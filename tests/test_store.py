"""Transaction boundaries exercised against real, temporary SQLite files."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from arena.store import Rejected, Store


def race(*actions):
    """Start independent transactions together and propagate worker errors."""
    gate = Barrier(len(actions), timeout=5)

    def run(action):
        gate.wait()
        action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        list(pool.map(run, actions))


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "arena.sqlite"
        self.now = 1000.0
        self.store = self.open_store()

    def open_store(self):
        return Store(self.path, clock=lambda: self.now)

    def queue(self, count=10):
        tokens = [self.store.register() for _ in range(count)]
        for token in tokens:
            self.store.change(token, "join", {})
        return tokens

    def test_workers_compete_when_one_rating_window_unlocks_two_groups(self):
        anchor = self.store.register()
        self.store.change(
            anchor, "profile", {"name": "First", "rating": 1350, "role": "Flex", "avatar": 0}
        )
        self.store.change(anchor, "join", {})
        tokens = [anchor, *self.queue(22)]  # All others are rated 1500.
        before = self.store.state(anchor)["queue"]
        self.assertEqual(len(before), 23)

        workers = [self.open_store() for _ in range(3)]
        self.now += 10  # The oldest player's radius changes from 100 to 200.
        race(*(worker.tick for worker in workers))
        self.store.change(anchor, "join", {})  # Retry after allocation.
        first = self.store.state(anchor)
        second = self.store.state(tokens[10])
        self.assertEqual(first["queue"], before[20:])
        self.assertNotEqual(first["match"]["id"], second["match"]["id"])
        for state, group in [(first, before[:10]), (second, before[10:20])]:
            self.assertCountEqual(
                [p["id"] for p in state["match"]["players"]], [p["id"] for p in group]
            )
        # A lost race must not leave a duplicate roster hidden behind a seat.
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM roster").fetchone()[0], 20)

    def test_last_accept_at_deadline_loses_even_when_sweeper_runs_late(self):
        tokens = self.queue()
        match = self.store.state(tokens[0])["match"]
        accept = {"match_id": match["id"], "accept": True}
        for token in tokens[:-1]:
            self.store.change(token, "ready", accept)

        self.now = match["deadline"]
        with self.assertRaises(Rejected):
            self.store.change(tokens[-1], "ready", accept)
        worker = self.open_store()
        worker.tick()
        after = worker.state(tokens[-1])
        self.assertIsNone(after["match"])
        self.assertEqual(
            [p["id"] for p in after["queue"]], [worker.state(t)["me"]["id"] for t in tokens[:-1]]
        )
        self.assertEqual({p["joined_at"] for p in after["queue"]}, {1000.0})

    def test_accept_just_before_deadline_survives_sweep_then_abandoned_lobby_expires(self):
        host = self.store.register()
        self.store.change(host, "demo", {})
        match = self.store.state(host)["match"]
        self.now = match["deadline"] - 0.01
        self.store.change(host, "ready", {"match_id": match["id"], "accept": True})
        self.now = match["deadline"]
        self.store.tick()
        live = self.store.state(host)["match"]
        self.assertEqual(live["status"], "live")
        self.now = live["deadline"]
        self.store.tick()
        state = self.store.state(host)
        self.assertIsNone(state["match"])
        self.assertEqual(state["queue"], [])
        self.assertEqual(state["history"], [])

    def test_decline_returns_others_to_original_positions_before_newcomer(self):
        tokens = self.queue(9)
        original = self.store.state(tokens[0])["queue"]
        self.now += 1
        declined = self.queue(1)[0]
        match = self.store.state(declined)["match"]
        self.now += 1
        newcomer = self.store.register()
        self.store.change(
            newcomer, "profile", {"name": "Late", "rating": 2200, "role": "Flex", "avatar": 1}
        )
        self.store.change(newcomer, "join", {})
        self.store.change(declined, "ready", {"match_id": match["id"], "accept": False})
        waiting = self.store.state(newcomer)["queue"]
        self.assertEqual(waiting[:-1], original)
        self.assertEqual(waiting[-1]["name"], "Late")

    def test_restart_retries_and_profile_changes_preserve_the_result(self):
        host, *others = self.queue()
        before = self.store.state(host)
        mid = before["match"]["id"]
        accept = {"match_id": mid, "accept": True}
        self.store.change(host, "ready", accept)
        restarted = self.open_store()
        recovered = restarted.state(host)["match"]
        self.assertEqual(recovered["id"], mid)
        self.assertEqual(
            [p["id"] for p in recovered["players"] if p["accepted"]], [before["me"]["id"]]
        )
        for token in others:
            restarted.change(token, "ready", accept)
        result = {"match_id": mid, "winner": "B"}
        restarted.change(host, "result", result)
        self.store.change(
            host, "profile", {"name": "Future", "rating": 2000, "role": "Duelist", "avatar": 7}
        )
        self.store.change(host, "join", {})
        restarted.change(host, "result", result)
        with self.assertRaises(Rejected):
            restarted.change(host, "result", {"match_id": mid, "winner": "A"})

        state = self.store.state(host)
        self.assertEqual([p["name"] for p in state["queue"]], ["Future"])
        self.assertEqual([m["winner"] for m in state["history"]], ["B"])
        roster = {p["id"]: p for p in state["history"][0]["players"]}
        for key, value in before["me"].items():
            self.assertEqual(roster[before["me"]["id"]][key], value)
