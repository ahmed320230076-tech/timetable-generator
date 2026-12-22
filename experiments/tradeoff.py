"""Experiment 4: what a lecture room is worth, and two limits that need no solver.

Both limits count classes that cannot be in a middle slot (not first or last of its day). Each
such class costs at least 1 point, so no complete timetable has fewer points than either limit.
"""

from collections import Counter
from dataclasses import replace

from solvers import with_lecture_rooms

from timetabler.diagnose import shortfall
from timetabler.exact import exact
from timetabler.improve import improve
from timetabler.score import day_positions
from timetabler.search import search


def middle_slots(problem):
    where, widths = day_positions(problem)
    return tuple(s for s in problem.slots if 0 < where[s.id][1] < widths[where[s.id][0]] - 1)


def rooms_limit(problem):
    """Lectures that find every large enough lecture room full in all the middle slots."""
    free = len(middle_slots(problem))
    sizes = Counter(
        problem.section_of[x.section].students for x in problem.lessons if x.kind == "Lecture"
    )
    return max(
        [0]
        + [
            sum(n for size, n in sizes.items() if size >= least)
            - free * sum(r.kind == "Lecture" and r.seats >= least for r in problem.rooms)
            for least in sizes
        ]
    )


def people_limit(problem, teachers=None):
    """Classes that find no qualified person free in the middle slots (maximum flow).

    Returns (classes, courses of the group that is short, the people of that group).
    """
    only_middle = replace(problem, slots=middle_slots(problem))
    return shortfall(only_middle, True, problem.teachers if teachers is None else teachers)


def short_groups(problem):
    """The short group split into the parts that share no person, the shortest first.

    Each part is (classes over, classes, courses, people, their free middle slots).
    """
    _, courses, people = people_limit(problem)
    need = Counter(x.course for x in problem.lessons)
    middle = middle_slots(problem)
    parts, left = [], list(courses)
    while left:
        linked, grown = set(), {left[0]}
        while grown != linked:
            linked = grown
            members = [t for t in people if linked & set(t.courses)]
            grown = linked | {c for t in members for c in t.courses if c in courses}
        left = [c for c in left if c not in linked]
        classes = sum(need[c] for c in linked)
        free = sum(s.day != t.day_off for t in members for s in middle)
        names = [c for c in courses if c in linked]
        parts.append((classes - free, classes, names, members, free))
    return sorted(parts, key=lambda part: -part[0])


def group_text(problem):
    return "; ".join(
        f"{classes} classes of {', '.join(courses)} for "
        f"{', '.join(t.name for t in people) or 'nobody'} ({free} free middle slots)"
        for _, classes, courses, people, free in short_groups(problem)
    )


def scarcest(problem):
    """The person a second one of whom would lower the people limit most; first on ties."""
    people = [t for t in problem.teachers if any(t in part[3] for part in short_groups(problem))]
    return min(people, key=lambda t: people_limit(one_more(problem, t))[0])


def one_more(problem, teacher):
    """The same faculty with a second person like `teacher`."""
    number = len(problem.teachers) + 1
    new = replace(teacher, id=f"T{number:02}", name=f"Teacher {number:02}")
    return replace(problem, teachers=(*problem.teachers, new))


def measure(problem, clock, label, seeds, steps, time_limit):
    """improve from every seed, then exact from the best of them: rows for one faculty."""
    head = {
        "lecture_rooms": sum(r.kind == "Lecture" for r in problem.rooms),
        "extra_like": label,
        "rooms_limit": rooms_limit(problem),
        "people_limit": people_limit(problem)[0],
        "people_group": "",  # filled in once per faculty, on the exact row
    }
    rows, best = [], None
    item = f"{head['lecture_rooms']} rooms" + (f", one more like {label}" if label else "")
    for seed in seeds:
        with clock.time("tradeoff", f"search and improve, {item}", seed):
            found = search(problem, seed)
            better = improve(problem, found.timetable, seed, steps)
        complete = not found.missing
        rows.append(
            head
            | {"method": "improve", "steps": steps, "seed": seed, "missing": len(found.missing)}
            | {"points": better.points if complete else "", "bound": "", "proven": ""}
        )
        if complete and (best is None or better.points < best.points):
            best = better
    start = best.timetable if best else ()
    with clock.time("tradeoff", f"exact, {item}"):
        result = exact(problem, start, time_limit=time_limit)
    missing = 0 if result.points is not None else ""
    rows.append(
        head
        | {"people_group": group_text(problem)}
        | {"method": "exact", "steps": "", "seed": "", "missing": missing}
        | {"points": "" if result.points is None else result.points}
        | {"bound": "" if result.bound is None else result.bound, "proven": result.optimal}
    )
    return rows


def tradeoff(problem, clock, counts, seeds, steps, time_limit, saved=lambda rows: None):
    """Each number of lecture rooms, then one more person at the first count people limit.

    `saved` is called after every faculty, so that a long run can be followed.
    """
    rows, what_if = [], None
    for count in counts:
        faculty = with_lecture_rooms(problem, count)
        new = measure(faculty, clock, "", seeds, steps, time_limit)
        rows += new
        saved(rows)
        head = new[0]
        if what_if is None and head["people_limit"] >= max(1, head["rooms_limit"]):
            what_if = faculty
    if what_if is not None:
        teacher = scarcest(what_if)
        rows += measure(one_more(what_if, teacher), clock, teacher.name, seeds, steps, time_limit)
        saved(rows)
    return rows
