import itertools
import random
import unittest

from arena.matching import Ticket, balance, rating_window, select_group
from arena.simulate import ROLES, _p95, _replay, compare


def tickets(count=10, *, rating=1500, joined_at=0):
    return [Ticket(str(i), rating, "Flex", joined_at) for i in range(count)]


class QueuePolicyTests(unittest.TestCase):
    def test_window_boundaries(self):
        self.assertEqual(rating_window(0), 100)
        self.assertEqual(rating_window(9.999), 100)
        self.assertEqual(rating_window(10), 200)
        self.assertEqual(rating_window(59.999), 600)
        self.assertIsNone(rating_window(60))

    def test_no_partial_lobby_or_future_arrival(self):
        queue = tickets(9) + [Ticket("later", 1500, "Flex", 100)]
        for policy in ("adaptive", "fifo"):
            self.assertEqual(select_group(queue, 99, policy), [])
            self.assertEqual(select_group(queue, 100, policy), queue)

    def test_stable_fifo_and_inclusive_rating_radius(self):
        oldest = Ticket("oldest", 1500, "Sentinel", 2)
        far = Ticket("far", 1399, "Duelist", 3)
        edge = Ticket("edge", 1600, "Controller", 3)
        others = tickets(10, joined_at=3)
        queue = [far, edge, *others, oldest]
        original = queue.copy()
        self.assertEqual(select_group(queue, 3), [oldest, edge, *others[:8]])
        fifo = [oldest, far, edge, *others[:7]]
        self.assertEqual(select_group(queue, 3, "fifo"), fifo)
        self.assertEqual(select_group(queue, 12), fifo)
        self.assertEqual(queue, original)

    def test_protects_oldest_until_unrestricted(self):
        queue = [Ticket("outlier", 100, "Flex", 1), *tickets(10, joined_at=2)]
        self.assertEqual(select_group(queue, 60), [])
        self.assertEqual(select_group(queue, 61), queue[:10])

    def test_unknown_policy(self):
        with self.assertRaises(ValueError):
            select_group([], 0, "typo")


class TeamBalanceTests(unittest.TestCase):
    def test_rejects_wrong_size_and_duplicate_identity(self):
        for group in (tickets(9), tickets(11), tickets(9) + [Ticket("0", 900, "Flex", 9)]):
            with self.assertRaises(ValueError):
                balance(group)

    def test_reproducible_tie_break(self):
        group = tickets()
        self.assertEqual(balance(group), (group[:5], group[5:]))

    def test_identical_ratings_reward_role_coverage(self):
        group = [Ticket(f"{role}{i}", 1500, role, 0) for role in ROLES for i in range(2)]
        for team in balance(group):
            self.assertEqual({p.role for p in team}, set(ROLES))

    def test_scores_match_exhaustive_oracle(self):
        # Independent search over all 252 labeled splits, including mirrors.
        rng = random.Random(123)
        for _ in range(20):
            group = [
                Ticket(str(i), rng.randrange(100, 3001), rng.choice(ROLES), 0) for i in range(10)
            ]
            a, b = balance(group)
            self.assertEqual((len(a), len(b)), (5, 5))
            self.assertCountEqual(a + b, group)

            def score(team, group=group):
                other = set(group).difference(team)
                gap = abs(sum(p.rating for p in team) - sum(p.rating for p in other))
                duplicates = sum(5 - len({p.role for p in side}) for side in (team, other))
                return gap, duplicates

            best = min(map(score, itertools.combinations(group, 5)))
            self.assertEqual(score(a), best)


class SimulationTests(unittest.TestCase):
    def test_deterministic_complete_replay(self):
        result = compare(100, 42, 1)
        self.assertEqual(result, compare(100, 42, 1))
        self.assertEqual(result["fifo"]["groups"], 10)
        self.assertEqual(result["adaptive"]["groups"], 10)
        self.assertGreaterEqual(result["adaptive"]["wait_mean"], result["fifo"]["wait_mean"])

    def test_without_new_arrivals_timer_finishes_queue(self):
        queue = tickets(9, joined_at=0.1) + [Ticket("last", 1800, "Duelist", 1.1)]
        fifo, adaptive = (_replay(queue, p) for p in ("fifo", "adaptive"))
        self.assertEqual(fifo["wait_mean"], 0.9)
        self.assertEqual(adaptive["wait_mean"], 19.9)
        self.assertEqual(adaptive["wait_p95"], 20)
        for result in (fifo, adaptive):
            self.assertEqual(result["groups"], 1)
            self.assertEqual(result["spread_mean"], 300)
            self.assertEqual(result["gap_mean"], 300)

    def test_immediate_lobbies_share_timestamp(self):
        queue = tickets(20)
        self.assertEqual(_replay(queue, "adaptive")["groups"], 2)
        self.assertEqual(_replay(queue, "fifo")["wait_p95"], 0)

    def test_nearest_rank(self):
        self.assertEqual(_p95(list(range(20, 0, -1))), 19)
        self.assertEqual(_p95([0.2]), 0.2)

    def test_rejects_partial_runs_and_invalid_rate(self):
        for players in (0, 11, -20, 20.0):
            with self.assertRaises(ValueError):
                compare(players=players)
        for rate in (0, -1, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                compare(rate=rate)
