"""The comparison stays honest: the original solver still has its three defects."""

from builders import FACULTY, files

from original_solver import solve_original
from timetabler.check import check


def unqualified(problem, timetable):
    return [p for p in timetable if p.lesson.course not in problem.teacher_of[p.teacher].courses]


def test_it_leaves_out_a_hundred_classes_and_uses_an_unqualified_person(faculty):
    for seed in range(3):
        timetable = solve_original(FACULTY, seed)
        assert 90 <= len(faculty.lessons) - len(timetable) <= 115
        wrong = unqualified(faculty, timetable)
        assert wrong
        assert {p.teacher for p in wrong} == {faculty.teachers[0].id}
        # everything the checker finds is one of the two defects
        broken = check(faculty, timetable, keep_days_off=True)
        assert len(broken) == len(faculty.lessons) - len(timetable) + len(wrong)


def test_trimming_the_names_repairs_most_of_it(faculty):
    for seed in range(3):
        timetable = solve_original(FACULTY, seed, trim=True)
        assert 0 <= len(faculty.lessons) - len(timetable) <= 5
        assert unqualified(faculty, timetable) == []


def test_a_class_without_a_place_is_dropped_silently(tmp_path):
    texts = files(
        slots=(1,),
        courses=[("C", "Lecture")],
        teachers=[("T1", "Ada", "X", None), ("T2", "Bob", "C", None)],
        rooms=[("R", "Lecture", 9)],
        sections=[("A", 5, "C"), ("B", 5, "C")],
    )
    for name, text in texts.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert len(solve_original(tmp_path, 0)) == 1  # two classes, one slot: no word about it
