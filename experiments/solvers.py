"""Experiments 1 and 2: who places every class, and with how few lecture rooms."""

from dataclasses import replace

from outputs import FACULTY

from original_solver import solve_original
from timetabler.check import check
from timetabler.diagnose import diagnose
from timetabler.search import greedy, search

OURS = {"greedy": greedy, "search": search}


def with_lecture_rooms(problem, count):
    """The first `count` lecture rooms of the file; beyond the last, copies with new ids."""
    lecture = [r for r in problem.rooms if r.kind == "Lecture"]
    copies = [
        replace(lecture[n % len(lecture)], id=f"extra-{n + 1}")
        for n in range(max(0, count - len(lecture)))
    ]
    others = [r for r in problem.rooms if r.kind != "Lecture"]
    return replace(problem, rooms=tuple(lecture[:count] + copies + others))


def judge(problem, timetable, keep_days_off):
    """What the checker finds, counted."""
    unqualified = sum(
        p.lesson.course not in problem.teacher_of[p.teacher].courses for p in timetable
    )
    return {
        "lessons": len(problem.lessons),
        "missing": len(problem.lessons) - len({p.lesson for p in timetable}),
        "unqualified": unqualified,
        "broken_rules": len(check(problem, timetable, keep_days_off)),
    }


def complete(problem, clock, seeds):
    """The original, the original with trimmed names, greedy and search."""
    rows = []
    for name, trim in (("original", False), ("original, names trimmed", True)):
        for seed in seeds:
            with clock.time("complete", name, seed):
                timetable = solve_original(FACULTY, seed, trim)
            rows.append(
                {"solver": name, "days_off": "kept", "seed": seed} | judge(problem, timetable, True)
            )
    for name, solver in OURS.items():
        for keep in (True, False):
            for seed in seeds:
                days_off = "kept" if keep else "ignored"
                with clock.time("complete", f"{name}, days off {days_off}", seed):
                    timetable = solver(problem, seed, keep).timetable
                rows.append(
                    {"solver": name, "days_off": days_off, "seed": seed}
                    | judge(problem, timetable, keep)
                )
    return rows


def rooms(problem, clock, seeds, counts):
    """Missing classes as lecture rooms are taken away from the end of the file."""
    rows = []
    for count in counts:
        fewer = with_lecture_rooms(problem, count)
        reasons = " / ".join(diagnose(fewer))
        for name, solver in OURS.items():
            for seed in seeds:
                with clock.time("rooms", f"{name}, {count} rooms", seed):
                    result = solver(fewer, seed)
                rows.append(
                    {
                        "lecture_rooms": count,
                        "solver": name,
                        "seed": seed,
                        "missing": len(result.missing),
                        "diagnose": reasons,
                    }
                )
    return rows
