"""The whole pipeline, shared by the command line and every other front end.

Search places the lessons, annealing makes the week comfortable, rooms are assigned along the
way, and then the independent checker and the score judge the result.
"""

import time
from dataclasses import dataclass

from timetabler.check import check
from timetabler.improve import improve
from timetabler.records import Lesson, Placed
from timetabler.score import Score, score
from timetabler.search import search


@dataclass(frozen=True)
class Solution:
    timetable: tuple[Placed, ...]
    missing: tuple[Lesson, ...]
    broken: tuple[str, ...]  # the checker's sentences, missing lessons included
    score: Score
    seconds: float

    @property
    def ok(self):
        return not self.broken


def solve(problem, seed=0, steps=200_000, keep_days_off=True, pinned=()):
    """Same problem, seed and options: same timetable."""
    began = time.perf_counter()
    found = search(problem, seed, keep_days_off, pinned)
    better = improve(problem, found.timetable, seed, steps, keep_days_off, pinned)
    return judge(problem, better.timetable, keep_days_off, time.perf_counter() - began)


def judge(problem, timetable, keep_days_off, seconds):
    """Wrap a timetable made by one of the solvers with what the checker and score say."""
    placed = {p.lesson for p in timetable}
    return Solution(
        timetable=tuple(timetable),
        missing=tuple(lesson for lesson in problem.lessons if lesson not in placed),
        broken=tuple(check(problem, timetable, keep_days_off)),
        score=score(problem, timetable),
        seconds=seconds,
    )
