"""Rooms need no search: within one slot, biggest section first, smallest room that fits.

Why this cannot fail when an assignment exists: a room that fits a big section fits every smaller
one. So if some section finds no free room, all rooms large enough for it hold sections at least
as large, and there are more such sections than such rooms. No assignment can exist then.
"""

from dataclasses import replace

from timetabler.records import KINDS


def assign_rooms(problem, timetable, pinned=()):
    """Return the timetable with a room for every lesson. Pinned lessons keep theirs.

    A teacher with two lessons in a row stays in the same room if the others still fit.
    """
    fixed = {placed.lesson for placed in pinned}
    in_slot = {slot.id: [] for slot in problem.slots}
    for placed in timetable:
        in_slot[placed.slot].append(placed)

    result, before = [], {}  # before: teacher -> room in the previous slot of the same day
    day = None
    for slot in problem.slots:
        if slot.day != day:
            day, before = slot.day, {}
        here = [p for p in in_slot[slot.id] if p.lesson in fixed]
        for kind in KINDS:
            waiting = [
                p for p in in_slot[slot.id] if p.lesson.kind == kind and p.lesson not in fixed
            ]
            held = {p.room for p in here}
            free = sorted(
                (r for r in problem.rooms if r.kind == kind and r.id not in held),
                key=lambda r: r.seats,
            )
            if _fit(problem, waiting, free) is None:
                raise ValueError(f"not enough {kind.lower()} rooms on {slot}")
            for placed in list(waiting):
                room = next((r for r in free if r.id == before.get(placed.teacher)), None)
                if room is None or room.seats < _students(problem, placed):
                    continue
                others = [p for p in waiting if p is not placed]
                left = [r for r in free if r is not room]
                if _fit(problem, others, left) is not None:
                    here.append(replace(placed, room=room.id))
                    waiting, free = others, left
            here += _fit(problem, waiting, free)
        before = {p.teacher: p.room for p in here}
        result += here
    return result


def _students(problem, placed):
    return problem.section_of[placed.lesson.section].students


def _fit(problem, waiting, free):
    """Give every waiting lesson a room from `free` (sorted by seats), or return None."""
    free = list(free)
    done = []
    for placed in sorted(waiting, key=lambda p: -_students(problem, p)):
        room = next((r for r in free if r.seats >= _students(problem, placed)), None)
        if room is None:
            return None
        free.remove(room)
        done.append(replace(placed, room=room.id))
    return done
