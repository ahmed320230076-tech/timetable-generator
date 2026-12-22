"""Placing the lessons: iterative forward search, and a greedy baseline.

Iterative forward search (T. Mueller, 2005; the method behind UniTime) takes an unplaced lesson,
puts it where it collides least and takes out what it collides with. A lesson that has been taken
out often becomes expensive to take out again, which breaks the circles. This version counts per
lesson, a simpler statistic than Mueller's counts per pair of assignments.
"""

import random
from dataclasses import dataclass

from timetabler.records import Lesson, Placed
from timetabler.rooms import assign_rooms
from timetabler.space import Board, Space


@dataclass(frozen=True)
class SearchResult:
    timetable: tuple[Placed, ...]
    missing: tuple[Lesson, ...]
    steps: int


def search(problem, seed=0, keep_days_off=True, pinned=(), max_steps=50_000):
    """Return the fullest timetable found within `max_steps` placements."""
    space = Space(problem, keep_days_off, pinned)
    space.require_possible()
    rng = random.Random(seed)
    board = Board(space)
    removed = [0] * len(problem.lessons)
    todo = list(space.movable)
    rng.shuffle(todo)
    hopeless = 0  # lessons that pinned lessons leave no place for
    best, best_at, steps = len(todo), list(board.at), 0
    while todo and steps < max_steps:
        steps += 1
        e = _take(rng, todo, space, removed)
        choice = _least_collisions(rng, board, e, removed)
        if choice is None:
            hopeless += 1
            continue
        t, i, out = choice
        for x in out:
            board.remove(x)
            removed[x] += 1
            todo.append(x)
        board.add(e, t, i)
        if len(todo) + hopeless < best:
            best, best_at = len(todo) + hopeless, list(board.at)
    return _result(board, best_at, steps)


def greedy(problem, seed=0, keep_days_off=True, pinned=()):
    """Hardest lessons first, first slot that fits, never take anything out."""
    space = Space(problem, keep_days_off, pinned)
    space.require_possible()
    rng = random.Random(seed)
    board = Board(space)
    slots = list(range(len(problem.slots)))
    rng.shuffle(slots)
    rank = {t: position for position, t in enumerate(slots)}
    # "Hardest" = fewest people who can teach it, ties in random order.
    teachers = [len({i for _, i in options}) for options in space.options]
    order = sorted(space.movable, key=lambda e: (teachers[e], rng.random()))
    for e in order:
        for t, i in sorted(space.options[e], key=lambda option: rank[option[0]]):
            if board.free(e, t, i):
                board.add(e, t, i)
                break
    return _result(board, board.at, len(order))


def _take(rng, todo, space, removed):
    """Remove one of a few random unplaced lessons: the one that looks hardest."""
    sample = rng.sample(range(len(todo)), min(5, len(todo)))
    pick = min(sample, key=lambda j: len(space.options[todo[j]]) / (1 + removed[todo[j]]))
    e = todo[pick]
    todo[pick] = todo[-1]
    todo.pop()
    return e


def _least_collisions(rng, board, e, removed):
    """(slot, teacher, lessons to take out) with the smallest cost, ties at random."""
    space = board.space
    s, slots = space.section[e], board.slots
    lowest, choices = None, []
    for t, i in space.options[e]:
        out = []
        same_section = board.section[s * slots + t]
        same_teacher = board.teacher[i * slots + t]
        if same_section is not None:
            out.append(same_section)
        if same_teacher is not None and same_teacher != same_section:
            out.append(same_teacher)
        level = board.full_level(e, t)
        if level >= 0:
            holders = [x for x in board.users[space.kind[e]][t] if space.level[x] >= level]
            if not holders:
                continue  # every such room is held by a pinned lesson
            if not any(x in out for x in holders):
                out.append(min(holders, key=lambda x: (removed[x], rng.random())))
        cost = sum(1 + removed[x] for x in out)
        if lowest is None or cost < lowest:
            lowest, choices = cost, [(t, i, out)]
        elif cost == lowest:
            choices.append((t, i, out))
    return rng.choice(choices) if choices else None


def _result(board, at, steps):
    space = board.space
    timetable = assign_rooms(space.problem, board.timetable(at), space.pinned)
    missing = tuple(space.problem.lessons[e] for e in space.movable if at[e] is None)
    return SearchResult(tuple(timetable), missing, steps)
