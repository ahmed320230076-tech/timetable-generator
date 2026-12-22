import random
from dataclasses import replace

import pytest
from builders import all_timetables, files, good, placed, small, tiny

from timetabler.check import check
from timetabler.model import load_files
from timetabler.records import Unsolvable
from timetabler.search import greedy, search


@pytest.mark.parametrize("seed", range(5))
def test_search_places_every_faculty_lesson_with_all_days_off_kept(faculty, seed):
    result = search(faculty, seed)
    assert result.missing == ()
    assert check(faculty, result.timetable, keep_days_off=True) == []


@pytest.mark.parametrize("seed", range(5))
def test_search_places_every_lesson_with_only_10_lecture_rooms(ten_rooms, seed):
    result = search(ten_rooms, seed)
    assert result.missing == ()
    assert check(ten_rooms, result.timetable, keep_days_off=True) == []


def test_search_needs_few_repairs(ten_rooms):
    """341 lessons, each placed at least once. Without remembering which lessons keep being taken
    out, the worst of these runs needs about 750 placements."""
    steps = [search(ten_rooms, seed).steps for seed in range(20)]
    assert max(steps) < 500


def test_greedy_takes_the_hardest_lessons_first(faculty):
    """In random order it misses about six times as many."""
    assert sum(len(greedy(faculty, seed).missing) for seed in range(20)) <= 10


def test_the_same_seed_gives_the_same_timetable(faculty):
    assert search(faculty, 3) == search(faculty, 3)
    assert search(faculty, 3).timetable != search(faculty, 4).timetable
    assert greedy(faculty, 3) == greedy(faculty, 3)
    assert greedy(faculty, 3).timetable != greedy(faculty, 4).timetable


def test_greedy_is_valid_and_says_what_it_missed(ten_rooms):
    results = [greedy(ten_rooms, seed) for seed in range(5)]
    for result in results:
        broken = check(ten_rooms, result.timetable, keep_days_off=True)
        assert broken == [f"{lesson}: missing from the timetable" for lesson in result.missing]
    assert any(result.missing for result in results)  # with 10 rooms greedy falls short


def test_search_finds_a_timetable_whenever_one_exists():
    rng = random.Random(3)
    solvable = 0
    for _ in range(150):
        problem = tiny(rng)
        keep = rng.random() < 0.7
        if next(all_timetables(problem, keep), None) is None:
            continue
        solvable += 1
        result = search(problem, keep_days_off=keep, max_steps=2000)
        assert check(problem, result.timetable, keep) == []
    assert solvable > 30


def test_an_impossible_week_is_filled_as_far_as_possible():
    problem = load_files(
        files(
            slots=(2,),
            courses=[("C", "Lecture")],
            teachers=[("T1", "Ada", "C", None), ("T2", "Bob", "C", None)],
            rooms=[("R", "Lecture", 9)],
            sections=[(s, 5, "C") for s in "ABC"],
        )
    )
    result = search(problem, max_steps=100)
    assert (len(result.timetable), len(result.missing), result.steps) == (2, 1, 100)


@pytest.mark.parametrize("solver", [search, greedy])
def test_pinned_lessons_stay(faculty, found, solver):
    pins = tuple(random.Random(4).sample(found, 40))
    for seed in (1, 2):
        result = solver(faculty, seed, pinned=pins)
        assert set(pins) <= set(result.timetable)
        broken = check(faculty, result.timetable, keep_days_off=True)
        assert broken == [f"{lesson}: missing from the timetable" for lesson in result.missing]


def test_pins_that_leave_no_room_make_a_lesson_missing():
    pin = placed("A", "MATH", "Lecture", "TS0", "L1", "T1")
    problem = replace(
        small(), rooms=tuple(r for r in small().rooms if r.id != "L2"), slots=small().slots[:1]
    )
    result = search(problem, pinned=[pin], max_steps=50)
    assert result.timetable[0] == pin
    assert "B, MATH lecture" in [str(lesson) for lesson in result.missing]


def test_a_pin_that_breaks_a_rule_is_refused():
    pin = replace(good()[0], teacher="T2", slot="TS3")
    with pytest.raises(ValueError, match="Bob does not teach on Monday"):
        search(small(), pinned=[pin])
    assert pin in search(small(), keep_days_off=False, pinned=[pin]).timetable


@pytest.mark.parametrize(
    ("change", "sentence"),
    [
        ({"teachers": [("T1", "Ada", "X", None)]}, "A, C lecture: nobody can teach C"),
        ({"rooms": [("R", "Lecture", 4)]}, "A, C lecture: no lecture room has 5 seats or more"),
        (
            {"slots": (2,), "teachers": [("T1", "Ada", "C", "Sunday")]},
            "A, C lecture: everyone who can teach it is off on every day",
        ),
    ],
)
def test_a_lesson_that_can_never_be_placed_stops_the_solver_with_a_sentence(change, sentence):
    parts = {
        "courses": [("C", "Lecture")],
        "teachers": [("T1", "Ada", "C", None)],
        "rooms": [("R", "Lecture", 9)],
        "sections": [("A", 5, "C")],
    }
    problem = load_files(files(**{**parts, **change}))
    for solver in (search, greedy):
        with pytest.raises(Unsolvable) as caught:
            solver(problem)
        assert str(caught.value) == sentence
