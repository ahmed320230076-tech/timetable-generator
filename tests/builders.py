"""Small problems written out by hand or at random, and slow but obvious reference answers."""

import itertools
from pathlib import Path

from timetabler.model import load_files
from timetabler.records import Lesson, Placed

FACULTY = Path(__file__).parent.parent / "data" / "faculty"
DAYS = ("Sunday", "Monday", "Tuesday")


def files(slots=(3, 3), courses=(), teachers=(), rooms=(), sections=()):
    """CSV texts. slots: per day; courses: (id, type); teachers: (id, name, courses, day off);
    rooms: (id, kind, seats); sections: (id, students, courses)."""
    times = [(day, p) for day, n in zip(DAYS, slots) for p in range(n)]
    tables = {
        "TimeSlots.csv": ["Day,StartTime,EndTime,TimeSlotID"]
        + [f"{day},{_hour(p)},TS{t}" for t, (day, p) in enumerate(times)],
        "Courses.csv": ["CourseID,CourseName,Credits,Type"]
        + [f"{c},Name of {c},2,{kind}" for c, kind in courses],
        "Instructor.csv": ["InstructorID,Name,PreferredSlots,QualifiedCourses"]
        + [
            f'{i},{name},{"Not on " + off if off else "Any time"},"{",".join(cs)}"'
            for i, name, cs, off in teachers
        ],
        "Rooms.csv": ["RoomID,Type,Capacity"] + [f"{r},{k},{n}" for r, k, n in rooms],
        "Sections.csv": ["SectionID,StudentCount,Courses"]
        + [f'{s},{n},"{",".join(cs)}"' for s, n, cs in sections],
    }
    return {name: "\n".join(lines) + "\n" for name, lines in tables.items()}


def _hour(p):
    """Start and end of the p-th slot of a day: 9:00 on, round the clock for very long days."""
    hour = (9 + p) % 24
    return f"{hour}:00,{hour + 1}:00" if hour < 23 else "23:00,23:59"


def small_files():
    return files(
        courses=[("MATH", "Lecture"), ("PHYS", "Lecture and Lab")],
        teachers=[
            ("T1", "Ada", ("MATH", "PHYS"), None),
            ("T2", "Bob", ("MATH", "PHYS"), "Monday"),
            ("T3", "Cem", ("MATH",), None),
        ],
        rooms=[("L1", "Lecture", 80), ("L2", "Lecture", 30), ("B1", "Lab", 35), ("B2", "Lab", 10)],
        sections=[("A", 25, ("MATH", "PHYS")), ("B", 50, ("MATH",))],
    )


def small():
    return load_files(small_files())


def placed(section, course, kind, slot, room, teacher):
    return Placed(Lesson(section, course, kind), slot, room, teacher)


def good():
    """A valid timetable of `small()`; TS0-TS2 are Sunday, TS3-TS5 Monday."""
    return [
        placed("A", "MATH", "Lecture", "TS0", "L2", "T1"),
        placed("A", "PHYS", "Lecture", "TS1", "L2", "T1"),
        placed("A", "PHYS", "Lab", "TS2", "B1", "T1"),
        placed("B", "MATH", "Lecture", "TS0", "L1", "T3"),
    ]


def tiny(rng):
    """A random problem with at most 6 lessons. Many are tight, some have no timetable."""
    courses = [(f"C{c}", rng.choice(["Lecture", "Lab", "Lecture and Lab"])) for c in range(3)]
    teachers = [
        (
            f"T{i}",
            f"Teacher {i}",
            rng.sample([c for c, _ in courses], rng.choice([1, 1, 2])),
            rng.choice([None, "Sunday", "Monday"]),
        )
        for i in range(rng.randint(1, 3))
    ]
    rooms = [("R0", "Lecture", rng.choice([20, 50])), ("R1", "Lab", rng.choice([20, 50]))]
    rooms += [(f"R{r}", rng.choice(["Lecture", "Lab"]), rng.choice([20, 50])) for r in (2, 3)]
    sections, lessons = [], 0
    for s in range(rng.randint(1, 3)):
        takes = rng.sample(courses, rng.choice([1, 2]))
        size = sum(2 if kind == "Lecture and Lab" else 1 for _, kind in takes)
        if lessons + size <= 6:
            lessons += size
            sections.append((f"S{s}", rng.choice([10, 20, 40]), [c for c, _ in takes]))
    slots = rng.choice([(2, 2), (3, 1), (2, 1), (4,), (3, 3)])
    return load_files(files(slots, courses, teachers, rooms, sections))


def rooms_fit(problem, lessons):
    """By brute force: can the lessons of one slot all have their own suitable room?"""
    return any(
        all(
            room.kind == lesson.kind and room.seats >= problem.section_of[lesson.section].students
            for lesson, room in zip(lessons, choice)
        )
        for choice in itertools.permutations(problem.rooms, len(lessons))
    )


def all_timetables(problem, keep_days_off=True):
    """Every complete valid timetable (rooms left empty), by trying everything."""
    options = []
    for lesson in problem.lessons:
        options.append(
            [
                (slot, teacher)
                for slot in problem.slots
                for teacher in problem.teachers
                if lesson.course in teacher.courses
                and not (keep_days_off and slot.day == teacher.day_off)
            ]
        )
    fits = {}

    def extend(chosen):
        e = len(chosen)
        if e == len(problem.lessons):
            yield [
                Placed(lesson, slot.id, "", teacher.id)
                for lesson, (slot, teacher) in zip(problem.lessons, chosen)
            ]
            return
        lesson = problem.lessons[e]
        for slot, teacher in options[e]:
            here = [x for x, (s, _) in zip(problem.lessons, chosen) if s == slot]
            if any(s == slot and t == teacher for s, t in chosen):
                continue
            if any(x.section == lesson.section for x in here):
                continue
            key = tuple(here + [lesson])
            if key not in fits:
                fits[key] = rooms_fit(problem, key)
            if fits[key]:
                yield from extend(chosen + [(slot, teacher)])

    yield from extend([])


def slow_points(problem, timetable):
    """The comfort points counted the long way, straight from their definition."""
    points = 0
    for section in problem.sections:
        total = sum(lesson.section == section.id for lesson in problem.lessons)
        share = -(-total // len(problem.days))
        for day in problem.days:
            slots = [slot.id for slot in problem.slots if slot.day == day]
            busy = sorted(
                slots.index(p.slot)
                for p in timetable
                if p.lesson.section == section.id and p.slot in slots
            )
            if busy:
                points += 3 * (busy[-1] - busy[0] + 1 - len(busy))
                points += sum(p in (0, len(slots) - 1) for p in busy)
                points += 2 * max(0, len(busy) - share)
    points += 4 * sum(
        problem.slot_of[p.slot].day == problem.teacher_of[p.teacher].day_off for p in timetable
    )
    return points
