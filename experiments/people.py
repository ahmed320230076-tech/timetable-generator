"""Experiment 5: which people cannot be replaced. Every answer comes with its proof."""

from dataclasses import replace

from timetabler.check import check
from timetabler.diagnose import diagnose
from timetabler.exact import exact
from timetabler.search import search


def decide(problem, seeds, time_limit):
    """(answer, proof by, reason): does a complete timetable exist?

    "impossible" needs a counting proof or the exact solver's, "possible" needs a timetable that
    the checker accepts. Anything else is "unknown".
    """
    reasons = diagnose(problem)
    if reasons:
        return "impossible", "diagnose", " / ".join(reasons)
    for seed in seeds:
        found = search(problem, seed)
        if not check(problem, found.timetable, keep_days_off=True):
            return "possible", "search", f"seed {seed}"
    result = exact(problem, time_limit=time_limit)
    if result.impossible:
        return "impossible", "exact", ""
    if result.timetable and not check(problem, result.timetable, keep_days_off=True):
        return "possible", "exact", ""
    return "unknown", "", ""


def people(problem, clock, seeds, time_limit, which=None):
    """Each teacher absent in turn."""
    rows = []
    for number, teacher in enumerate(problem.teachers):
        if which is not None and number not in which:
            continue
        without = replace(problem, teachers=tuple(t for t in problem.teachers if t != teacher))
        with clock.time("people", f"without {teacher.name}"):
            answer, how, reason = decide(without, seeds, time_limit)
        rows.append(
            {
                "teacher": teacher.id,
                "name": teacher.name,
                "answer": answer,
                "proof_by": how,
                "reason": reason,
            }
        )
    return rows
