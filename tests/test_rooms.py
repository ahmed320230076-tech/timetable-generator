import random

import pytest
from builders import files, placed, rooms_fit

from timetabler.check import check
from timetabler.model import load_files
from timetabler.rooms import assign_rooms


def parallel(sizes, seats, slots=(1,)):
    """len(sizes) sections with one lecture each, and lecture rooms of the given sizes."""
    return load_files(
        files(
            slots=slots,
            courses=[("C", "Lecture")],
            teachers=[(f"T{i}", f"Teacher {i}", "C", None) for i in range(len(sizes))],
            rooms=[(f"R{r}", "Lecture", n) for r, n in enumerate(seats)],
            sections=[(f"S{i}", n, "C") for i, n in enumerate(sizes)],
        )
    )


def one_slot(problem, slot="TS0"):
    return [
        placed(lesson.section, "C", "Lecture", slot, "", f"T{i}")
        for i, lesson in enumerate(problem.lessons)
    ]


def test_rooms_succeed_exactly_when_brute_force_does():
    rng = random.Random(2)
    outcomes = set()
    for _ in range(300):
        problem = parallel(
            [rng.choice([10, 20, 30]) for _ in range(rng.randint(1, 4))],
            [rng.choice([10, 20, 30]) for _ in range(rng.randint(1, 4))],
        )
        possible = rooms_fit(problem, problem.lessons)
        outcomes.add(possible)
        if possible:
            assert check(problem, assign_rooms(problem, one_slot(problem))) == []
        else:
            with pytest.raises(ValueError, match="not enough lecture rooms"):
                assign_rooms(problem, one_slot(problem))
    assert outcomes == {True, False}


def test_a_teacher_in_two_slots_in_a_row_keeps_the_room():
    problem = parallel([10, 30], [30, 30, 10], slots=(2, 1))
    timetable = [
        placed("S0", "C", "Lecture", "TS0", "", "T0"),
        placed("S1", "C", "Lecture", "TS1", "", "T0"),
    ]
    first, second = assign_rooms(problem, timetable)
    assert first.room == "R2"  # the smallest that fits
    assert second.room == "R0"  # R2 is too small for the second lesson

    problem = parallel([30, 10], [10, 30], slots=(2, 1))
    timetable = [
        placed("S0", "C", "Lecture", "TS0", "", "T0"),
        placed("S1", "C", "Lecture", "TS1", "", "T0"),
    ]
    assert [p.room for p in assign_rooms(problem, timetable)] == ["R1", "R1"]
    timetable[1] = placed("S1", "C", "Lecture", "TS2", "", "T0")  # the next day
    assert [p.room for p in assign_rooms(problem, timetable)] == ["R1", "R0"]


def test_keeping_a_room_never_takes_it_from_someone_who_needs_it():
    problem = parallel([30, 10, 30], [30, 10], slots=(2,))
    timetable = [
        placed("S0", "C", "Lecture", "TS0", "", "T0"),
        placed("S1", "C", "Lecture", "TS1", "", "T0"),
        placed("S2", "C", "Lecture", "TS1", "", "T2"),
    ]
    assert {p.lesson.section: p.room for p in assign_rooms(problem, timetable)} == {
        "S0": "R0",
        "S1": "R1",
        "S2": "R0",
    }


def test_pinned_lessons_keep_their_room():
    problem = parallel([10, 10], [30, 10])
    pin = placed("S0", "C", "Lecture", "TS0", "R1", "T0")
    other = placed("S1", "C", "Lecture", "TS0", "", "T1")
    result = assign_rooms(problem, [pin, other], pinned=[pin])
    assert [p.room for p in result] == ["R1", "R0"]
