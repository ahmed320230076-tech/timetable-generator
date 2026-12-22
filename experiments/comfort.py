"""Experiment 3: how comfortable the week is, and one section's week to look at."""

from statistics import median

from outputs import FACULTY

from original_solver import solve_original
from timetabler.exact import exact
from timetabler.improve import improve
from timetabler.score import day_positions, score
from timetabler.search import search

COUNTS = ("gaps", "edges", "over", "day_off", "room_changes", "points")


def counted(problem, method, steps, seed, timetable, bound="", proven=""):
    found = score(problem, timetable)
    missing = len(problem.lessons) - len(timetable)
    return (
        {"method": method, "steps": steps, "seed": seed, "missing": missing}
        | {name: getattr(found, name) for name in COUNTS}
        | {"bound": bound, "proven": proven}
    )


def comfort(problem, clock, seeds, steps, time_limit):
    """search, then improve with each number of steps, then exact from the best of those.

    Returns the rows of comfort.csv and the timetables of seed 0, for the week.
    """
    rows, starts, first = [], [], {}
    for seed in seeds:
        with clock.time("comfort", "search", seed):
            found = search(problem, seed).timetable
        rows.append(counted(problem, "search", "", seed, found))
        if seed == seeds[0]:
            first["search"] = found
        for n in steps:
            with clock.time("comfort", f"improve, {n} steps (without search)", seed):
                better = improve(problem, found, seed, n)
            rows.append(counted(problem, "improve", n, seed, better.timetable))
            starts.append(better)
            if seed == seeds[0] and n == steps[-1]:
                first["improve"] = better.timetable
    best = min(starts, key=lambda s: s.points)
    with clock.time("comfort", "exact", ""):
        result = exact(problem, best.timetable, time_limit=time_limit)
    # With 2 workers the solver's timetable differs between runs. If it is no better than
    # the start, count the start, so that the file is the same every time.
    shown = best.timetable if result.points == best.points else result.timetable
    row = counted(problem, "exact", "", "", shown, result.bound, result.optimal)
    if shown != best.timetable:
        # Room changes cost nothing, so the two workers settle them differently each run.
        row["room_changes"] = ""
    rows.append(row)
    return rows, first


def median_section(problem, timetable):
    """The section whose number of missing classes is the median; first in the file on ties."""
    placed = {p.lesson for p in timetable}
    missing = {s.id: 0 for s in problem.sections}
    for lesson in problem.lessons:
        missing[lesson.section] += lesson not in placed
    middle = median(missing.values())
    # With an even number of sections the median can lie between two values.
    closest = min(abs(n - middle) for n in missing.values())
    return next(s for s, n in missing.items() if abs(n - middle) == closest)


def week(problem, first, steps):
    """Rows of week.csv: every slot of the chosen section in three timetables."""
    original = solve_original(FACULTY, 0)
    section = median_section(problem, original)
    where, widths = day_positions(problem)
    versions = (("as handed in", original, ""), ("search", first["search"], ""))
    rows = []
    for name, timetable, n in (*versions, ("improve", first["improve"], steps)):
        mine = {p.slot: p.lesson for p in timetable if p.lesson.section == section}
        head = {"version": name, "steps": n, "section": section}
        for slot in problem.slots:
            day, position = where[slot.id]
            lesson = mine.get(slot.id)
            rows.append(
                head
                | {
                    "day": slot.day,
                    "position": position,
                    "start": slot.start,
                    "course": lesson.course if lesson else "",
                    "kind": lesson.kind if lesson else "",
                }
            )
        placed = set(mine.values())
        rows += [
            head | {"day": "", "position": "", "start": "", "course": x.course, "kind": x.kind}
            for x in problem.lessons
            if x.section == section and x not in placed
        ]
    return rows
