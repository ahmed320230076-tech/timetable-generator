"""A timetable as a CSV file, so that any timetable, also a hand-made one, can be checked."""

import csv
import io
from pathlib import Path

from timetabler.csvtable import read_rows
from timetabler.records import KINDS, Lesson, LoadError, Placed

COLUMNS = (
    "SectionID", "CourseID", "CourseName", "Type", "Day", "StartTime", "EndTime", "TimeSlotID",
    "RoomID", "InstructorID", "InstructorName",
)  # fmt: skip
# The other columns are for people and are not read back.
NEEDED = ("SectionID", "CourseID", "Type", "TimeSlotID", "RoomID", "InstructorID")


def to_csv(problem, timetable):
    """The text of the file, in order of time, then of the sections."""
    when = {slot.id: index for index, slot in enumerate(problem.slots)}
    who = {section.id: index for index, section in enumerate(problem.sections)}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for placed in sorted(
        timetable,
        key=lambda p: (when[p.slot], who[p.lesson.section], p.lesson.course, p.lesson.kind),
    ):
        lesson, slot = placed.lesson, problem.slot_of[placed.slot]
        writer.writerow(
            (
                lesson.section,
                lesson.course,
                problem.course_of[lesson.course].name,
                lesson.kind,
                slot.day,
                slot.start,
                slot.end,
                slot.id,
                placed.room,
                placed.teacher,
                problem.teacher_of[placed.teacher].name,
            )
        )
    return out.getvalue()


def write_timetable(path, problem, timetable):
    Path(path).write_text(to_csv(problem, timetable), encoding="utf-8", newline="\n")


def parse_timetable(text, name="timetable.csv"):
    errors = []
    rows = read_rows(name, text, NEEDED, errors)
    for line, row in rows:
        if row["Type"] not in KINDS:
            errors.append(f"{name}, line {line}: unknown Type '{row['Type']}' (use Lecture or Lab)")
    if errors:
        raise LoadError(errors)
    return [
        Placed(
            Lesson(row["SectionID"], row["CourseID"], row["Type"]),
            row["TimeSlotID"],
            row["RoomID"],
            row["InstructorID"],
        )
        for _, row in rows
    ]


def read_timetable(path):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise LoadError([f"{path.name}: not a UTF-8 text file"]) from None
    return parse_timetable(text, path.name)
