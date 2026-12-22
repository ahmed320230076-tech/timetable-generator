"""Loading the five CSV files of a faculty into a Problem.

Every name is trimmed: "MTH111, ACM215" once cost the original program a quarter of its classes.
Day names are brought to one form, times must be times, and the slots come out in the order of
the week: gaps and the first or last class of a day are counted from that order.
"""

import re
from collections import Counter
from pathlib import Path

from timetabler.clock import parse_time
from timetabler.csvtable import read_rows
from timetabler.records import (
    KINDS,
    Course,
    Lesson,
    LoadError,
    Placed,
    Problem,
    Room,
    Section,
    Slot,
    Teacher,
    Unsolvable,
)

__all__ = [
    "FILES", "KINDS", "Course", "Lesson", "LoadError", "Placed", "Problem", "Room", "Section",
    "Slot", "Teacher", "Unsolvable", "load", "load_files",
]  # fmt: skip

FILES = {
    "TimeSlots.csv": ("Day", "StartTime", "EndTime", "TimeSlotID"),
    "Courses.csv": ("CourseID", "CourseName", "Credits", "Type"),
    "Instructor.csv": ("InstructorID", "Name", "PreferredSlots", "QualifiedCourses"),
    "Rooms.csv": ("RoomID", "Type", "Capacity"),
    "Sections.csv": ("SectionID", "StudentCount", "Courses"),
}
COURSE_TYPES = {"Lecture": ("Lecture",), "Lab": ("Lab",), "Lecture and Lab": KINDS}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MAX_SLOTS_A_DAY = 16  # the points of a day are a table with 2 ** slots entries


def load(folder):
    """Load a Problem from a folder that holds the five files."""
    texts, errors = {}, []
    if not Path(folder).is_dir():
        raise LoadError([f"{folder}: not a folder"])
    for name in FILES:
        path = Path(folder) / name
        if path.is_file():
            try:
                texts[name] = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                errors.append(f"{name}: not a UTF-8 text file")
                texts[name] = None
    return _build(texts, errors)


def load_files(files):
    """Load a Problem from {file name: text}, for callers that never touch the disk."""
    return _build(dict(files), [])


def _build(texts, errors):
    rows = {}
    for name, columns in FILES.items():
        if name not in texts:
            errors.append(f"{name}: missing file")
        elif texts[name] is not None:
            before = len(errors)
            rows[name] = read_rows(name, texts[name], columns, errors)
            if not rows[name] and len(errors) == before:
                what = "no time slots" if name == "TimeSlots.csv" else "no rows below the header"
                errors.append(f"{name}: {what}")

    def records(name, key, make):
        """One record per row with a new id; `make` returns None for a row it rejects."""
        first, made = {}, []
        for line, row in rows.get(name, []):
            where = f"{name}, line {line}"
            if not row[key]:
                errors.append(f"{where}: {key} is empty")
            elif row[key] in first:
                line_before = first[row[key]]
                errors.append(f"{where}: {key} {row[key]} is already used on line {line_before}")
            else:
                first[row[key]] = line
                record = make(where, row)
                if record is not None:
                    made.append(record)
        return tuple(made), first

    def number(where, row, column):
        if re.fullmatch(r"[0-9]{1,9}", row[column]):
            return int(row[column])
        errors.append(f"{where}: {column} is not a whole number: '{row[column]}'")
        return None

    a_day = Counter()
    spelled = {}  # day without case -> the way it is written first
    clocks = {}  # time slot id -> (start, end) in minutes

    def slot(where, row):
        day = _day(row["Day"])
        day = spelled.setdefault(day.casefold(), day)
        if not day:
            errors.append(f"{where}: Day is empty")
        else:
            a_day[day] += 1
            if a_day[day] == MAX_SLOTS_A_DAY + 1:  # said once for each day
                errors.append(f"{where}: more than {MAX_SLOTS_A_DAY} time slots on {day}")
        times = []
        for column in ("StartTime", "EndTime"):
            try:
                times.append(parse_time(row[column]))
            except ValueError as error:
                errors.append(f"{where}: {column}: {error}")
        if len(times) == 2:
            if times[1] <= times[0]:
                errors.append(f"{where}: the time slot does not end after it starts")
            else:
                clocks[row["TimeSlotID"]] = tuple(times)
        return Slot(row["TimeSlotID"], day, row["StartTime"], row["EndTime"])

    def course(where, row):
        credit = number(where, row, "Credits")
        kinds = COURSE_TYPES.get(row["Type"])
        if kinds is None:
            errors.append(f"{where}: unknown Type '{row['Type']}' (use {', '.join(COURSE_TYPES)})")
        return Course(row["CourseID"], row["CourseName"], credit, kinds or ())

    slots, slot_lines = records("TimeSlots.csv", "TimeSlotID", slot)
    slots = _in_week_order(slots, clocks)
    errors += _overlaps(slots, clocks, slot_lines)
    courses, course_lines = records("Courses.csv", "CourseID", course)

    def teacher(where, row):
        wish = row["PreferredSlots"]
        day_off = None
        if wish.startswith("Not on "):
            name = _day(wish.removeprefix("Not on ").strip())
            day_off = name if name in WEEKDAYS else spelled.get(name.casefold())
        if wish not in ("", "Any time") and day_off is None:
            errors.append(f"{where}: unknown PreferredSlots '{wish}' (Any time, or Not on <day>)")
        return Teacher(
            row["InstructorID"], row["Name"], _names(row["QualifiedCourses"]), day_off=day_off
        )

    def room(where, row):
        if row["Type"] not in KINDS:
            errors.append(f"{where}: unknown Type '{row['Type']}' (use Lecture or Lab)")
        return Room(row["RoomID"], row["Type"], number(where, row, "Capacity"))

    def section(where, row):
        wanted = [c.strip() for c in row["Courses"].split(",") if c.strip()]
        for name, times in Counter(wanted).items():
            if times > 1:
                errors.append(f"{where}: course {name} is listed twice")
            if "Courses.csv" in rows and course_lines and name not in course_lines:
                errors.append(f"{where}: unknown course {name}")
        return Section(row["SectionID"], number(where, row, "StudentCount"), tuple(wanted))

    teachers, teacher_lines = records("Instructor.csv", "InstructorID", teacher)
    rooms, _ = records("Rooms.csv", "RoomID", room)
    sections, _ = records("Sections.csv", "SectionID", section)
    if errors:
        raise LoadError(errors)

    course_of = {c.id: c for c in courses}
    lessons = tuple(
        Lesson(s.id, name, kind)
        for s in sections
        for name in s.courses
        for kind in course_of[name].kinds
    )
    warnings = _warnings(slots, course_of, teachers, teacher_lines, lessons)
    return Problem(slots, courses, teachers, rooms, sections, lessons, warnings)


def _day(name):
    """The weekday that `name` is or shortens ("mon", "THURS"), else the name as written."""
    short = name.casefold()
    fits = [day for day in WEEKDAYS if len(short) >= 3 and day.casefold().startswith(short)]
    return fits[0] if len(fits) == 1 else name


def _in_week_order(slots, clocks):
    """Days in the order of their first row; within a day by the clock."""
    days = {day: n for n, day in enumerate(dict.fromkeys(s.day for s in slots))}
    return tuple(sorted(slots, key=lambda s: (days[s.day], clocks.get(s.id, (0, 0)))))


def _overlaps(slots, clocks, lines):
    """One sentence for every slot that starts before an earlier one of its day has ended."""
    errors, last = [], None  # last: of the slots of the day so far, the one that ends last
    for slot in slots:
        if slot.id not in clocks:
            continue
        start, end = clocks[slot.id]
        same_day = last is not None and last.day == slot.day
        if same_day and start < clocks[last.id][1]:
            first, second = sorted((lines[last.id], lines[slot.id]))
            errors.append(
                f"TimeSlots.csv, lines {first} and {second}: two time slots on {slot.day} overlap"
            )
        if not same_day or end > clocks[last.id][1]:
            last = slot
    return errors


def _names(text):
    return tuple(dict.fromkeys(name.strip() for name in text.split(",") if name.strip()))


def _warnings(slots, course_of, teachers, lines, lessons):
    """Things that look wrong but still leave a meaningful problem."""
    warnings = []
    days = {slot.day for slot in slots}
    for teacher in teachers:
        if teacher.day_off and teacher.day_off not in days:
            warnings.append(
                f"Instructor.csv, line {lines[teacher.id]}: the wish of {teacher.name} to keep "
                f"{teacher.day_off} free changes nothing: no time slot is on that day"
            )
        unknown = [name for name in teacher.courses if name not in course_of]
        if unknown:
            warnings.append(
                f"Instructor.csv, line {lines[teacher.id]}: {teacher.name} is qualified for "
                f"courses that Courses.csv does not list: {', '.join(unknown)}"
            )
    taught = {name for teacher in teachers for name in teacher.courses}
    for name in dict.fromkeys(lesson.course for lesson in lessons):
        if name not in taught:
            warnings.append(f"Instructor.csv: nobody can teach {name} ({course_of[name].name})")
    return tuple(warnings)
