"""The soft goals: how comfortable a week is. Fewer points are better.

A section's day is a bit mask (bit p = busy in the p-th slot of that day), so the points of a day
are a table lookup, which the solvers use in their inner loop.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Weights:
    gap: int = 3
    edge: int = 1
    over: int = 2
    day_off: int = 4


@dataclass(frozen=True)
class Score:
    gaps: int  # empty slots between two lessons of a section
    edges: int  # lessons in the first or last slot of a day
    over: int  # lessons above the even share of a section's day
    day_off: int  # lessons on the teacher's free day
    room_changes: int  # two lessons in a row in different rooms; reported, not scored
    points: int


def even_share(lessons, days):
    """ceil(lessons / days): more than this on one day is a heavy day."""
    return -(-lessons // days)


def day_counts(mask, width, share):
    """(gaps, edges, over) of one day of `width` slots."""
    if not mask:
        return 0, 0, 0
    busy = mask.bit_count()
    first = (mask & -mask).bit_length() - 1
    last = mask.bit_length() - 1
    ends = 1 | (1 << (width - 1))  # one bit only when the day has a single slot
    return last - first + 1 - busy, (mask & ends).bit_count(), max(0, busy - share)


def day_table(width, share, weights):
    """Points of every possible day, indexed by its mask."""
    table = []
    for mask in range(1 << width):
        gaps, edges, over = day_counts(mask, width, share)
        table.append(weights.gap * gaps + weights.edge * edges + weights.over * over)
    return table


def day_positions(problem):
    """For every slot id: (index of its day, position within that day); and each day's width."""
    widths = [0] * len(problem.days)
    where = {}
    for slot in problem.slots:
        day = problem.days.index(slot.day)
        where[slot.id] = (day, widths[day])
        widths[day] += 1
    return where, widths


def score(problem, timetable, weights=Weights()):  # noqa: B008 (frozen, safe as a default)
    """Count the soft goals of a timetable whose ids are all known (see `check`)."""
    where, widths = day_positions(problem)
    wanted = {section.id: 0 for section in problem.sections}
    for lesson in problem.lessons:
        wanted[lesson.section] += 1

    masks, taught = {}, {}
    day_off = 0
    for placed in timetable:
        day, position = where[placed.slot]
        key = (placed.lesson.section, day)
        masks[key] = masks.get(key, 0) | 1 << position
        day_off += problem.slot_of[placed.slot].day == problem.teacher_of[placed.teacher].day_off
        taught.setdefault(placed.teacher, {})[day, position] = placed.room

    gaps = edges = over = 0
    for (section, day), mask in masks.items():
        counts = day_counts(mask, widths[day], even_share(wanted[section], len(widths)))
        gaps, edges, over = gaps + counts[0], edges + counts[1], over + counts[2]

    changes = sum(
        week.get((day, position + 1), room) != room
        for week in taught.values()
        for (day, position), room in week.items()
    )
    points = (
        weights.gap * gaps + weights.edge * edges + weights.over * over + weights.day_off * day_off
    )
    return Score(gaps, edges, over, day_off, changes, points)
