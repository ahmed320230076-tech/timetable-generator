import random

import pytest
from builders import files, good, placed, slow_points, small, tiny

from timetabler.check import check
from timetabler.improve import improve
from timetabler.model import load_files
from timetabler.score import Weights, score
from timetabler.search import search


@pytest.mark.parametrize("keep", [True, False])
def test_on_random_problems_no_rule_is_broken_and_the_points_are_right(keep):
    rng = random.Random(5)
    better = 0
    for case in range(150):
        problem = tiny(rng)
        try:
            found = search(problem, case, keep, max_steps=100)
        except ValueError:
            continue
        start = list(found.timetable)
        result = improve(problem, start, case, 300, keep)
        assert check(problem, result.timetable, keep) == check(problem, start, keep)
        assert result.points == score(problem, result.timetable).points
        assert result.points == slow_points(problem, result.timetable)
        assert result.points <= score(problem, start).points
        better += result.points < score(problem, start).points
    assert better > 10


def test_it_finds_a_much_better_week_for_the_faculty(faculty, found):
    start = score(faculty, found).points
    result = improve(faculty, found, seed=1, steps=200_000)
    assert check(faculty, result.timetable, keep_days_off=True) == []
    assert (
        result.points
        == score(faculty, result.timetable).points
        == slow_points(faculty, result.timetable)
    )
    assert start > 400
    assert result.points < 100
    assert improve(faculty, found, seed=1, steps=200_000) == result


def test_the_seed_matters(faculty, found):
    one, two = (improve(faculty, found, seed, 5000).timetable for seed in (1, 2))
    assert one != two


def test_two_lessons_swap_when_no_slot_is_free():
    """A full week: only swaps can bring the two lessons of each section next to each other."""
    problem = load_files(
        files(
            slots=(2, 2),
            courses=[(c, "Lecture") for c in "ABCD"],
            teachers=[("T1", "Ada", "AC", "Monday"), ("T2", "Bob", "BD", "Sunday")],
            rooms=[("R", "Lecture", 9), ("Q", "Lecture", 9)],
            sections=[("S", 5, "ABCD")],
        )
    )
    start = [
        placed("S", "A", "Lecture", "TS2", "R", "T1"),
        placed("S", "B", "Lecture", "TS0", "R", "T2"),
        placed("S", "C", "Lecture", "TS3", "R", "T1"),
        placed("S", "D", "Lecture", "TS1", "R", "T2"),
    ]
    before = score(problem, start)
    result = improve(problem, start, steps=2000, keep_days_off=False)
    assert (before.day_off, score(problem, result.timetable).day_off) == (4, 0)
    assert result.points == before.points - 16


def test_pinned_lessons_do_not_move(faculty, found):
    pins = tuple(random.Random(6).sample(found, 100))
    result = improve(faculty, found, steps=50_000, pinned=pins)
    assert set(pins) <= set(result.timetable)
    assert result.points < score(faculty, found).points
    assert result.points == score(faculty, result.timetable).points
    assert check(faculty, result.timetable, keep_days_off=True) == []


def test_other_weights_are_used(faculty, found):
    weights = Weights(gap=0, edge=0, over=0, day_off=1)
    result = improve(faculty, found, steps=2000, weights=weights)
    assert result.points == score(faculty, result.timetable, weights).points == 0


def test_zero_steps_and_an_empty_timetable():
    assert improve(small(), good(), steps=0).points == score(small(), good()).points
    assert improve(small(), [], steps=10).timetable == ()


def test_what_it_refuses():
    clash = good() + [placed("B", "MATH", "Lecture", "TS1", "L1", "T3")]
    with pytest.raises(ValueError, match="in the timetable 2 times"):
        improve(small(), clash, steps=10)
    moved = placed("A", "MATH", "Lecture", "TS5", "L2", "T1")
    with pytest.raises(ValueError, match="pinned lesson must be in the timetable"):
        improve(small(), good(), steps=10, pinned=[moved])
