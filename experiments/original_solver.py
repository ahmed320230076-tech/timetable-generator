"""The solver of the course project as handed in, bugs included, kept for comparison.

It does what `load_and_process_data` and `solve_greedy` of the Flask program did, with the csv
module instead of pandas and without the web server. The defects are deliberate; do not fix them:

1. The list of qualified courses is split at commas without trimming, so in "MTH111, ACM215"
   nobody is qualified for " ACM215".
2. A course without a qualified person goes to the first person in the file.
3. A class that finds no place is left out; the program still reports success.
"""

import csv
import random
from pathlib import Path

from timetabler.records import Lesson, Placed


def _rows(folder, name):
    with open(Path(folder) / name, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source, skipinitialspace=True))


def solve_original(folder, seed, trim=False):
    """Return what the original would have shown. `trim=True` repairs defect 1 only."""
    courses = {row["CourseID"]: row for row in _rows(folder, "Courses.csv")}
    sections = _rows(folder, "Sections.csv")
    rooms = _rows(folder, "Rooms.csv")
    instructors = _rows(folder, "Instructor.csv")
    times = _rows(folder, "TimeSlots.csv")

    qualified = {}
    for row in instructors:
        names = row["QualifiedCourses"].split(",") if row["QualifiedCourses"] else []
        qualified[row["InstructorID"]] = {n.strip() for n in names} if trim else set(names)

    events = []
    for section in sections:
        for course in (c.strip() for c in section["Courses"].split(",")):
            if course not in courses:
                continue
            kind = courses[course]["Type"]
            for one in ("Lecture", "Lab") if kind == "Lecture and Lab" else (kind,):
                events.append((course, section["SectionID"], one, int(section["StudentCount"])))
    events.sort(key=lambda e: (e[2] == "Lecture", -e[3]))

    order = [row["TimeSlotID"] for row in times]
    random.Random(seed).shuffle(order)
    day = {row["TimeSlotID"]: row["Day"] for row in times}
    wish = {row["InstructorID"]: row["PreferredSlots"] for row in instructors}

    busy_rooms, busy_teachers, busy_sections = set(), set(), set()
    solution = []
    for course, section, kind, students in events:
        teachers = [i for i, names in qualified.items() if course in names]
        teachers = teachers or [instructors[0]["InstructorID"]]
        fitting = sorted(
            (r for r in rooms if r["Type"] == kind and int(r["Capacity"]) >= students),
            key=lambda r: int(r["Capacity"]),
        )
        spot = next(
            (
                (t, r["RoomID"], i)
                for t in order
                if (t, section) not in busy_sections
                for r in fitting
                if (t, r["RoomID"]) not in busy_rooms
                for i in teachers
                if (t, i) not in busy_teachers and f"Not on {day[t]}" not in wish[i]
            ),
            None,
        )
        if spot is None:
            continue  # the original printed a warning on the server and carried on
        t, room, teacher = spot
        busy_rooms.add((t, room))
        busy_teachers.add((t, teacher))
        busy_sections.add((t, section))
        solution.append(Placed(Lesson(section, course, kind), t, room, teacher))
    return solution
