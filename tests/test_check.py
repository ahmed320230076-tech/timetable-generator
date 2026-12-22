"""Each kind of mistake, planted into a good timetable, gives exactly its own sentences."""

from dataclasses import replace

import pytest
from builders import good, placed, small

from timetabler.check import check


def plant(*changes, extra=()):
    """The good timetable with some entries changed: (index, {field: value})."""
    timetable = good()
    for index, fields in changes:
        timetable[index] = replace(timetable[index], **fields)
    return timetable + list(extra)


def test_the_good_timetable_is_good():
    assert check(small(), good(), keep_days_off=True) == []


@pytest.mark.parametrize(
    ("timetable", "sentences"),
    [
        (good()[1:], ["A, MATH lecture: missing from the timetable"]),
        (
            plant(extra=[placed("B", "PHYS", "Lecture", "TS5", "L1", "T1")]),
            ["B, PHYS lecture: not a lesson that any section takes"],
        ),
        (
            plant(extra=[placed("A", "MATH", "Lecture", "TS5", "L2", "T3")]),
            ["A, MATH lecture: in the timetable 2 times"],
        ),
        (
            plant((3, {"teacher": "T1"})),
            ["B, MATH lecture: Ada already teaches on Sunday 9:00"],
        ),
        (
            plant((1, {"room": "L1"}), (3, {"slot": "TS1"})),
            ["B, MATH lecture: room L1 is already taken on Sunday 10:00"],
        ),
        (
            plant((1, {"slot": "TS0", "room": "L1", "teacher": "T2"}), (3, {"slot": "TS4"})),
            ["A, PHYS lecture: the section already has a lesson on Sunday 9:00"],
        ),
        (plant((1, {"teacher": "T3"})), ["A, PHYS lecture: Cem is not qualified for PHYS"]),
        (plant((2, {"room": "L2"})), ["A, PHYS lab: room L2 is a lecture room"]),
        (
            plant((3, {"slot": "TS4", "room": "L2"})),
            ["B, MATH lecture: room L2 has 30 seats for 50 students"],
        ),
        (plant((0, {"slot": "TS9"})), ["A, MATH lecture: unknown time slot TS9"]),
        (plant((0, {"room": "Z1"})), ["A, MATH lecture: unknown room Z1"]),
        (plant((0, {"teacher": "T9"})), ["A, MATH lecture: unknown teacher T9"]),
    ],
)
def test_each_planted_mistake_is_reported_and_nothing_else(timetable, sentences):
    assert check(small(), timetable) == sentences


def test_free_days_are_a_rule_only_when_asked():
    timetable = plant((1, {"teacher": "T2", "slot": "TS4"}))
    assert check(small(), timetable) == []
    assert check(small(), timetable, keep_days_off=True) == [
        "A, PHYS lecture: Bob does not teach on Monday"
    ]


def test_a_part_of_a_timetable_can_be_judged():
    assert check(small(), good()[:2], complete=False) == []
    assert len(check(small(), [])) == 4
