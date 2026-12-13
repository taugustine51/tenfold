"""Deterministic lobby selection and team balancing. No I/O or wall clock."""

from dataclasses import dataclass
from itertools import combinations

TEAM_SIZE = 5
ROLES = ("Duelist", "Controller", "Initiator", "Sentinel", "Flex")
LOBBY_SIZE = 2 * TEAM_SIZE
WINDOW_STEP_SECONDS = 10
UNRESTRICTED_AFTER = 60


@dataclass(frozen=True, slots=True)
class Ticket:
    id: str
    rating: int
    role: str
    joined_at: float  # seconds on the same clock as select_group's now


def rating_window(wait: float) -> int | None:
    """Return the maximum absolute distance from the oldest player's rating."""
    if wait >= UNRESTRICTED_AFTER:
        return None
    steps = int(max(0.0, wait) // WINDOW_STEP_SECONDS)
    return 100 * (steps + 1)


def select_group(queue: list[Ticket], now: float, policy: str = "adaptive") -> list[Ticket]:
    """Choose ten available players, preserving arrival order within each window.

    The queue owner is responsible for unique tickets. Equal timestamps retain
    the input order, so callers should use an insertion sequence as a tie-break.
    """
    if policy not in ("fifo", "adaptive"):
        raise ValueError("policy must be 'fifo' or 'adaptive'")
    waiting = sorted((p for p in queue if p.joined_at <= now), key=lambda p: p.joined_at)
    if len(waiting) < LOBBY_SIZE:
        return []
    anchor = waiting[0]
    radius = rating_window(now - anchor.joined_at) if policy == "adaptive" else None
    if radius is None:
        return waiting[:LOBBY_SIZE]

    group = []
    for player in waiting:
        if abs(player.rating - anchor.rating) <= radius:
            group.append(player)
            if len(group) == LOBBY_SIZE:
                return group
    return []


def _score(a: list[Ticket], b: list[Ticket]) -> tuple[int, int]:
    gap = abs(sum(p.rating for p in a) - sum(p.rating for p in b))
    diversity = len({p.role for p in a}) + len({p.role for p in b})
    return gap, -diversity


def balance(group: list[Ticket]) -> tuple[list[Ticket], list[Ticket]]:
    """Minimize the rating gap, then maximize distinct preferred roles.

    Holding the first player on A removes mirrored assignments. There are
    C(9, 4) = 126 candidates. The first equally good assignment wins.
    """
    if len(group) != LOBBY_SIZE or len({p.id for p in group}) != LOBBY_SIZE:
        raise ValueError("balancing requires ten distinct players")

    def assignments():
        remaining = range(1, LOBBY_SIZE)
        for picks in combinations(remaining, TEAM_SIZE - 1):
            a = [group[0], *(group[i] for i in picks)]
            b = [group[i] for i in remaining if i not in picks]
            yield a, b

    return min(assignments(), key=lambda teams: _score(*teams))
