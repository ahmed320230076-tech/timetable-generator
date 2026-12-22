"""Simulated annealing on the comfort points, without ever breaking a hard rule.

One kind of move: a lesson goes to another slot, perhaps with another teacher. If exactly one
other lesson is in the way there, that one takes the slot that was left (a swap).
"""

import math
import random
from dataclasses import dataclass

from timetabler.check import check
from timetabler.records import Placed
from timetabler.rooms import assign_rooms
from timetabler.score import Weights, day_positions, day_table, even_share, score
from timetabler.space import Board, Space

HOT, COLD = 3.0, 0.15  # temperature at the first and the last step, in points


@dataclass(frozen=True)
class Improved:
    timetable: tuple[Placed, ...]
    points: int  # kept up to date move by move; equals score(...).points


def improve(
    problem,
    timetable,
    seed=0,
    steps=200_000,
    keep_days_off=True,
    pinned=(),
    weights=Weights(),  # noqa: B008 (frozen)
):
    """Return the most comfortable timetable seen. Lessons that are absent stay absent."""
    broken = check(problem, timetable, keep_days_off, complete=False)
    if broken:
        raise ValueError(f"cannot improve a timetable that breaks a rule: {broken[0]}")
    if not set(pinned) <= set(timetable):
        raise ValueError("every pinned lesson must be in the timetable, unchanged")
    space = Space(problem, keep_days_off, pinned)
    rng = random.Random(seed)
    board = Board(space)

    where, widths = day_positions(problem)
    day = [where[slot.id][0] for slot in problem.slots]
    bit = [1 << where[slot.id][1] for slot in problem.slots]
    wanted = [0] * len(problem.sections)
    for s in space.section:
        wanted[s] += 1
    shared = {}  # sections with the same share use the same tables
    tables = []
    for n in wanted:
        share = even_share(n, len(widths))
        if share not in shared:
            shared[share] = [day_table(width, share, weights) for width in widths]
        tables.append(shared[share])
    masks = [[0] * len(widths) for _ in problem.sections]
    fixed = {placed.lesson for placed in pinned}
    for placed in timetable:
        e, t = space.index[placed.lesson], space.slot_index[placed.slot]
        masks[space.section[e]][day[t]] |= bit[t]
        if placed.lesson not in fixed:
            board.add(e, t, space.teacher_index[placed.teacher])

    def shift(s, a, b):
        """Change of a section's points when one lesson goes from slot a to the free slot b."""
        mask, table, d, d2 = masks[s], tables[s], day[a], day[b]
        if d == d2:
            return table[d][mask[d] ^ bit[a] ^ bit[b]] - table[d][mask[d]]
        return (
            table[d][mask[d] ^ bit[a]]
            - table[d][mask[d]]
            + table[d2][mask[d2] ^ bit[b]]
            - table[d2][mask[d2]]
        )

    movable = [e for e in space.movable if board.at[e] is not None]
    allowed = [set(options) for options in space.options]
    off, section_of, slots = space.off, space.section, board.slots
    free_day = weights.day_off
    now = score(problem, timetable, weights).points
    best, best_at = now, list(board.at)
    heat = HOT
    for step in range(steps if movable else 0):
        if step % 256 == 0:
            heat = HOT * (COLD / HOT) ** (step / steps)
        e = movable[int(rng.random() * len(movable))]
        t, i = board.at[e]
        options = space.options[e]
        t2, i2 = options[int(rng.random() * len(options))]
        if t2 == t and i2 == i:
            continue
        s = section_of[e]
        f = board.section[s * slots + t2]
        g = board.teacher[i2 * slots + t2]
        f = None if f == e else f
        g = None if g == e else g
        if f is not None and g is not None and f != g:
            continue  # two lessons in the way
        h = f if f is not None else g
        delta = free_day * (off[i2][t2] - off[i][t])
        if h is None:
            if t2 != t:
                delta += shift(s, t, t2)
        else:
            if t2 == t:
                continue
            j, sh = board.at[h][1], section_of[h]
            delta += free_day * (off[j][t] - off[j][t2])
            if sh != s:
                delta += shift(s, t, t2) + shift(sh, t2, t)
        if delta > 0 and rng.random() >= math.exp(-delta / heat):
            continue

        # The points are acceptable; now see whether the hard rules allow the move.
        board.remove(e)
        if h is not None:
            board.remove(h)
        ok = board.free(e, t2, i2)
        if ok:
            board.add(e, t2, i2)
            if h is not None:
                ok = (t, j) in allowed[h] and board.free(h, t, j)
                if ok:
                    board.add(h, t, j)
                else:
                    board.remove(e)
        if not ok:
            board.add(e, t, i)
            if h is not None:
                board.add(h, t2, j)
            continue

        if t2 != t and (h is None or sh != s):
            masks[s][day[t]] ^= bit[t]
            masks[s][day[t2]] ^= bit[t2]
            if h is not None:
                masks[sh][day[t2]] ^= bit[t2]
                masks[sh][day[t]] ^= bit[t]
        now += delta
        if now < best:
            best, best_at = now, list(board.at)

    result = assign_rooms(problem, board.timetable(best_at), space.pinned)
    return Improved(tuple(result), best)
