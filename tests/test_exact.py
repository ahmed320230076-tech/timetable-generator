"""CP-SAT against brute force on tiny problems, and the annealing against CP-SAT."""

import random
import sys
from dataclasses import replace

import pytest
from builders import all_timetables, good, slow_points, small, tiny

from timetabler.check import check
from timetabler.diagnose import diagnose
from timetabler.improve import improve
from timetabler.records import Placed
from timetabler.score import Weights
from timetabler.search import search

pytest.importorskip("ortools")
from timetabler.exact import _not_worse, exact  # noqa: E402


def test_exact_equals_brute_force_and_the_other_parts_never_contradict_it():
    rng = random.Random(7)
    solvable = impossible = explained = 0
    for case in range(100):
        problem = tiny(rng)
        keep = case % 2 == 0
        best = min((slow_points(problem, t) for t in all_timetables(problem, keep)), default=None)
        proof = exact(problem, keep_days_off=keep, time_limit=10)
        reasons = diagnose(problem, keep)
        if best is None:
            impossible += 1
            explained += bool(reasons)
            assert proof.impossible and proof.timetable == ()
            continue
        solvable += 1
        assert reasons == []
        assert (proof.points, proof.bound, proof.optimal, proof.impossible) == (
            best,
            best,
            True,
            False,
        )
        assert check(problem, proof.timetable, keep) == []
        found = search(problem, case, keep)
        annealed = improve(problem, found.timetable, case, 300, keep)
        assert annealed.points >= proof.points
    assert solvable >= 20 and impossible >= 5 and explained >= 5


def test_a_pinned_lesson_is_part_of_what_is_minimised():
    """Pin one lesson of a random valid timetable and compare with brute force again.

    The pin gets the smallest room that fits, which by exchange costs no timetable.
    """
    rng = random.Random(10)
    compared = 0
    for _ in range(120):
        problem = tiny(rng)
        valid = list(all_timetables(problem))
        if not valid:
            continue
        chosen = rng.choice(rng.choice(valid))
        lesson = chosen.lesson
        students = problem.section_of[lesson.section].students
        fitting = [r for r in problem.rooms if r.kind == lesson.kind and r.seats >= students]
        pin = replace(chosen, room=min(fitting, key=lambda r: r.seats).id)
        best = min(
            slow_points(problem, t)
            for t in valid
            if replace(t[problem.lessons.index(lesson)], room=pin.room) == pin
        )
        proof = exact(problem, pinned=[pin], time_limit=10)
        assert pin in proof.timetable
        assert (proof.points, proof.bound, proof.optimal) == (best, best, True)
        compared += 1
    assert compared > 20


def test_the_worse_of_two_timetables_is_never_returned():
    better, worse = exact(small()).timetable, tuple(good())
    low, high = slow_points(small(), better), slow_points(small(), worse)
    assert low < high
    assert _not_worse(small(), Weights(), (worse, high), better) == (better, low)
    assert _not_worse(small(), Weights(), (better, low), worse) == (better, low)
    assert _not_worse(small(), Weights(), ((), None), worse) == (worse, high)


def test_a_pinned_lesson_stays_and_counts():
    pin = Placed(small().lessons[0], "TS2", "L2", "T1")
    proof = exact(small(), pinned=[pin])
    assert pin in proof.timetable
    assert proof.optimal
    free = exact(small())
    assert proof.points >= free.points
    best = min(
        slow_points(small(), t)
        for t in all_timetables(small())
        if (t[0].slot, t[0].teacher) == ("TS2", "T1")
    )
    assert proof.points == best


def test_a_pinned_lesson_on_a_free_day_is_part_of_the_lower_limit(monkeypatch):
    """The limit of an unfinished run must count it, so the run is reported as unfinished."""
    from ortools.sat.python import cp_model

    solve = cp_model.CpSolver.solve

    def unfinished(solver, model):
        solve(solver, model)
        return cp_model.FEASIBLE

    monkeypatch.setattr(cp_model.CpSolver, "solve", unfinished)
    pin = Placed(small().lessons[0], "TS3", "L2", "T2")  # Bob is off on Monday
    best = min(
        slow_points(small(), t)
        for t in all_timetables(small(), keep_days_off=False)
        if (t[0].slot, t[0].teacher) == ("TS3", "T2")
    )
    proof = exact(small(), pinned=[pin], keep_days_off=False)
    assert (proof.points, proof.bound, proof.optimal) == (best, best, True)


def test_the_start_is_kept_when_nothing_better_is_found():
    free = exact(small())
    again = exact(small(), start=free.timetable)
    assert again.points == free.points
    # a start that breaks a rule must not be handed back
    broken = good()[:3]
    assert check(small(), exact(small(), start=broken).timetable) == []


def test_without_or_tools_the_message_says_what_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "ortools.sat.python", None)
    with pytest.raises(ImportError, match=r"timetable-generator\[exact\]"):
        exact(small())
