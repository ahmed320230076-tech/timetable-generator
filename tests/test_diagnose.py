import itertools
import random
from dataclasses import replace

from builders import all_timetables, files, tiny

from timetabler.diagnose import diagnose, irreplaceable
from timetabler.model import load_files


def faculty_of(**change):
    parts = {
        "slots": (2,),
        "courses": [("A", "Lecture"), ("B", "Lecture")],
        "teachers": [("T1", "Ada", "A", None), ("T2", "Bob", "AB", None)],
        "rooms": [("R1", "Lecture", 50), ("R2", "Lecture", 20)],
        "sections": [("S1", 5, "AB")],
    }
    return load_files(files(**{**parts, **change}))


def test_nothing_is_claimed_for_a_problem_that_works(faculty):
    assert diagnose(faculty_of()) == []
    assert diagnose(faculty) == []


def test_a_section_with_more_lessons_than_slots():
    problem = faculty_of(slots=(1,))
    assert "S1 has 2 lessons a week, but there are only 1 time slots" in diagnose(problem)


def test_too_few_large_rooms():
    problem = faculty_of(sections=[(s, 40, "A") for s in ("S1", "S2", "S3")])
    assert (
        "3 lecture lessons have 40 students or more, but the 1 lecture rooms with 40 seats or "
        "more offer only 2 places in 2 time slots"
    ) in diagnose(problem)


def test_too_few_teacher_hours_names_the_courses_and_the_people():
    problem = faculty_of(
        courses=[("A", "Lecture"), ("B", "Lecture"), ("C", "Lecture")],
        teachers=[("T1", "Ada", "AB", None), ("T2", "Bob", "C", None)],
        sections=[("S1", 5, "AC"), ("S2", 5, "B"), ("S3", 5, "A")],
    )
    assert diagnose(problem) == [
        "A, B: 3 lessons a week, but only Ada can teach them, with 2 free slots together"
    ]


def test_nobody_can_teach_it():
    problem = faculty_of(teachers=[("T1", "Ada", "A", None)])
    assert diagnose(problem) == ["B: 1 lessons a week, but nobody can teach them"]


def test_free_days_count_only_when_they_are_rules():
    problem = faculty_of(slots=(1, 1), teachers=[("T1", "Ada", "AB", "Monday")])
    assert len(diagnose(problem, keep_days_off=True)) == 1
    assert diagnose(problem, keep_days_off=False) == []


def test_the_flow_equals_a_check_of_every_group_of_courses():
    """Hall's theorem: lessons can all be handed out unless some group of courses needs more
    than its people have. Try every group, and compare with the maximum flow."""
    rng = random.Random(8)
    seen = set()
    for _ in range(300):
        courses = "ABCDE"[: rng.randint(1, 5)]
        teachers = [
            (f"T{i}", f"N{i}", rng.sample(courses, rng.randint(1, len(courses))), None)
            for i in range(rng.randint(1, 4))
        ]
        problem = faculty_of(
            slots=(rng.randint(1, 4),),
            courses=[(c, "Lecture") for c in courses],
            teachers=teachers,
            rooms=[(f"R{r}", "Lecture", 99) for r in range(60)],
            sections=[(f"S{s}", 5, rng.choice(courses)) for s in range(rng.randint(1, 12))],
        )
        short = any(
            sum(lesson.course in group for lesson in problem.lessons)
            > len(problem.slots) * sum(bool(set(cs) & set(group)) for _, _, cs, _ in teachers)
            for n in range(1, len(courses) + 1)
            for group in itertools.combinations(courses, n)
        )
        assert bool(diagnose(problem)) == short
        seen.add(short)
    assert seen == {True, False}


def test_it_never_claims_impossible_for_a_solvable_problem():
    rng = random.Random(9)
    for _ in range(300):
        problem = tiny(rng)
        if next(all_timetables(problem), None) is not None:
            assert diagnose(problem) == []


def test_irreplaceable_people():
    problem = faculty_of()  # only Bob can teach B
    assert [t.name for t in irreplaceable(problem)] == ["Bob"]
    assert irreplaceable(faculty_of(slots=(1,), teachers=[("T1", "Ada", "AB", None)])) == []
    short = replace(problem, teachers=problem.teachers[:1])
    assert irreplaceable(short) == []  # already impossible by the count: nobody in particular


def test_irreplaceable_people_of_the_faculty(faculty):
    for teacher in irreplaceable(faculty):
        without = replace(faculty, teachers=tuple(t for t in faculty.teachers if t != teacher))
        assert diagnose(without)
    assert irreplaceable(faculty)
