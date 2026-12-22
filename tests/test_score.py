import random

import pytest
from builders import files, good, placed, slow_points, small

from timetabler.model import load_files
from timetabler.score import Score, Weights, day_counts, day_table, even_share, score


def week(*slots, teacher="T1", rooms=None):
    """One section with four lectures on two days of four slots (share 2); slots 0-3, 4-7."""
    problem = load_files(
        files(
            slots=(4, 4),
            courses=[(c, "Lecture") for c in "ABCD"],
            teachers=[("T1", "Ada", "ABCD", "Monday")],
            rooms=[("R1", "Lecture", 9), ("R2", "Lecture", 9)],
            sections=[("S", 5, "ABCD")],
        )
    )
    rooms = rooms or ["R1"] * len(slots)
    timetable = [
        placed("S", course, "Lecture", f"TS{slot}", room, teacher)
        for course, slot, room in zip("ABCD", slots, rooms)
    ]
    return score(problem, timetable)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (week(1, 2), Score(0, 0, 0, 0, 0, 0)),
        (week(1, 3), Score(1, 1, 0, 0, 0, 3 + 1)),  # one empty slot, one lesson at the end
        (week(0, 3), Score(2, 2, 0, 0, 0, 6 + 2)),
        (week(0, 1, 2), Score(0, 1, 1, 0, 0, 1 + 2)),  # three lessons where the share is two
        (week(0, 1, 2, 3), Score(0, 2, 2, 0, 0, 2 + 4)),
        (week(5, 6), Score(0, 0, 0, 2, 0, 8)),  # Monday is the teacher's free day
        (week(1, 2, rooms=["R1", "R2"]), Score(0, 0, 0, 0, 1, 0)),  # reported, not scored
        (week(2, 1, rooms=["R2", "R1"]), Score(0, 0, 0, 0, 1, 0)),
        (week(1, 5, rooms=["R1", "R2"]), Score(0, 0, 0, 1, 0, 4)),  # not in a row
    ],
)
def test_small_weeks_counted_by_hand(result, expected):
    assert result == expected


def test_the_last_slot_of_a_day_and_the_first_of_the_next_are_not_in_a_row():
    assert week(3, 4, rooms=["R1", "R2"]).room_changes == 0


def test_weights_are_used():
    assert score(small(), good(), Weights(gap=0, edge=10, over=0, day_off=0)).points == 30


def test_the_share_is_rounded_up():
    assert [even_share(n, 5) for n in (0, 1, 5, 6, 10, 11)] == [0, 1, 1, 2, 2, 3]


def test_tables_equal_a_direct_count_on_random_days():
    rng = random.Random(1)
    for _ in range(500):
        width, share = rng.randint(1, 8), rng.randint(1, 4)
        weights = Weights(*(rng.randint(0, 9) for _ in range(4)))
        busy = sorted(rng.sample(range(width), rng.randint(0, width)))
        gaps = busy[-1] - busy[0] + 1 - len(busy) if busy else 0
        edges = sum(p in (0, width - 1) for p in busy)
        over = max(0, len(busy) - share)
        mask = sum(1 << p for p in busy)
        assert day_counts(mask, width, share) == (gaps, edges, over)
        assert day_table(width, share, weights)[mask] == (
            weights.gap * gaps + weights.edge * edges + weights.over * over
        )


def test_score_equals_the_long_count_on_the_faculty(faculty, found):
    assert score(faculty, found).points == slow_points(faculty, found)
