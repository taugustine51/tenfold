"""Replay one synthetic arrival trace through two queue policies."""

import argparse
import json
import math
import random
import statistics

from .matching import (
    LOBBY_SIZE,
    ROLES,
    UNRESTRICTED_AFTER,
    WINDOW_STEP_SECONDS,
    Ticket,
    balance,
    select_group,
)


def _arrivals(players: int, seed: int, rate: float) -> list[Ticket]:
    rng = random.Random(seed)
    now = 0.0
    arrivals = []
    for index in range(players):
        now += rng.expovariate(rate)
        if not math.isfinite(now):
            raise ValueError("rate is too small to simulate")
        rating = max(100, min(3000, round(rng.gauss(1500, 300))))
        arrivals.append(Ticket(str(index), rating, rng.choice(ROLES), now))
    return arrivals


def _next_expansion(oldest: Ticket, now: float) -> float:
    """Wake up even when the last player has already joined."""
    for seconds in range(WINDOW_STEP_SECONDS, UNRESTRICTED_AFTER + 1, WINDOW_STEP_SECONDS):
        # Rounding (joined_at + seconds) down can leave the age just shy of
        # a boundary. Move to the next representable instant after it.
        when = math.nextafter(oldest.joined_at + seconds, math.inf)
        if when > now:
            return when
    raise RuntimeError("an unrestricted queue with ten players must form a group")


def _p95(values: list[float]) -> float:
    """Nearest-rank percentile."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def _replay(arrivals: list[Ticket], policy: str) -> dict:
    queue = []
    waits, gaps, spreads = [], [], []
    pending = iter(arrivals)
    upcoming = next(pending, None)
    wake = math.inf
    while upcoming or wake < math.inf:
        now = min(upcoming.joined_at if upcoming else math.inf, wake)
        while upcoming and upcoming.joined_at <= now:
            queue.append(upcoming)
            upcoming = next(pending, None)

        while group := select_group(queue, now, policy):
            a, b = balance(group)
            waits.extend(now - p.joined_at for p in group)
            gaps.append(abs(sum(p.rating for p in a) - sum(p.rating for p in b)))
            ratings = [p.rating for p in group]
            spreads.append(max(ratings) - min(ratings))
            matched = {p.id for p in group}
            queue = [p for p in queue if p.id not in matched]

        # Fewer than ten players cannot form a group before another arrival.
        wake = _next_expansion(queue[0], now) if len(queue) >= LOBBY_SIZE else math.inf

    if queue:
        raise ValueError("incomplete lobby at the end of the arrival trace")
    result: dict[str, float | int] = {"groups": len(gaps)}
    for metric, values in (("wait", waits), ("gap", gaps), ("spread", spreads)):
        result[f"{metric}_mean"] = round(statistics.fmean(values), 2)
        result[f"{metric}_p95"] = round(_p95(values), 2)
    return result


def compare(players: int = 1000, seed: int = 42, rate: float = 1.0) -> dict:
    """Use paired arrivals and the same team balancer for both policies."""
    if type(players) is not int or players <= 0 or players % LOBBY_SIZE:
        raise ValueError("players must be a positive multiple of ten")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0:
        raise ValueError("rate must be a finite positive number of players per second")
    arrivals = _arrivals(players, seed, rate)
    return {
        "players": players,
        "seed": seed,
        "rate": rate,
        "fifo": _replay(arrivals, "fifo"),
        "adaptive": _replay(arrivals, "adaptive"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--players", type=int, default=1000, help="positive multiple of ten")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rate", type=float, default=1.0, help="mean arrivals per second")
    args = parser.parse_args()
    try:
        result = compare(args.players, args.seed, args.rate)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
