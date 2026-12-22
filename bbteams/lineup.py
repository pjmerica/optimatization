"""Exact best-ball lineup scoring and draft-legality checks, independent of the solver.

These are used to verify every solver answer, so they are written as plainly as possible.
"""
from __future__ import annotations

from .config import CORE_SLOTS, FLEX_POS, FLEX_SLOTS


def best_lineup(players: list[tuple[str, str, float]]) -> tuple[float, list[tuple[str, str]]]:
    """Best ball lineup for one week, as Underdog fills it.

    players: (player_id, position, points) for every rostered player; a player with no game
    that week has 0 points. Every slot that can be filled is filled, even by a negative score.
    Returns (total, [(player_id, slot)]).

    Greedy is exact here: each core slot takes its position's best scorers, then FLEX takes the
    best remaining RB/WR/TE. (Swapping a core player into FLEX never helps, because core slots
    only accept their own position.)
    """
    by_pos: dict[str, list[tuple[float, str]]] = {}
    for pid, pos, pts in players:
        by_pos.setdefault(pos, []).append((pts, pid))
    for lst in by_pos.values():
        lst.sort(key=lambda t: (-t[0], t[1]))
    total, chosen, leftovers = 0.0, [], []
    for pos, n in CORE_SLOTS.items():
        lst = by_pos.get(pos, [])
        for pts, pid in lst[:n]:
            total += pts
            chosen.append((pid, pos))
        if pos in FLEX_POS:
            leftovers.extend(lst[n:])
    leftovers.sort(key=lambda t: (-t[0], t[1]))
    for pts, pid in leftovers[:FLEX_SLOTS]:
        total += pts
        chosen.append((pid, "FLEX"))
    return total, chosen


def is_draftable(adps: list[float], picks: list[int], slack: float = 0.0) -> bool:
    """Can a team at these picks take all these players? A player is available at pick p
    if p <= adp + slack. Sorting both lists and pairing them is the best possible assignment."""
    if len(adps) > len(picks):
        return False
    a = sorted(adps)
    p = sorted(picks)[: len(a)]
    return all(pk <= ad + slack for ad, pk in zip(a, p))


def assign_picks(players: list[tuple[str, float]], picks: list[int]) -> list[tuple[int, str]]:
    """Pair players with picks: earliest ADP at the earliest pick. Returns (pick, player_id)."""
    order = sorted(players, key=lambda t: (t[1], t[0]))
    return list(zip(sorted(picks), [pid for pid, _ in order]))
