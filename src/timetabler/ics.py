"""A timetable as an iCalendar file (RFC 5545): one weekly event for every lesson passed in.

Times are "floating": 9:00 is 9:00 wherever the calendar is read, as on a printed timetable.
"""

import hashlib
from datetime import UTC, date, datetime, timedelta

from timetabler.clock import parse_time
from timetabler.records import Placed

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MAX_WEEKS = 104


class CalendarError(ValueError):
    """Why no calendar can be written, in one sentence."""


def lessons_of(problem, timetable, what, name):
    """The lessons of one section, teacher or room; `what` says which of the three."""
    known = {"section": problem.section_of, "teacher": problem.teacher_of, "room": problem.room_of}
    if name not in known[what]:
        raise CalendarError(f"there is no {what} {name}")
    chosen = [p for p in timetable if (p.lesson.section if what == "section" else _of(p, what))
              == name]  # fmt: skip
    if not chosen:
        raise CalendarError(f"{what} {name} has no lessons in this timetable")
    return chosen


def _of(placed: Placed, what):
    return placed.teacher if what == "teacher" else placed.room


def to_ics(problem, timetable, first_day: date, weeks: int, stamp: datetime):
    """The text of the calendar, with CRLF line ends.

    Each lesson starts on the first date from `first_day` on that has its weekday and repeats
    `weeks` times. `stamp` is when the file was made; a time without a zone is taken as UTC.
    """
    if not 1 <= weeks <= MAX_WEEKS:
        raise CalendarError(f"the number of weeks must be from 1 to {MAX_WEEKS}")
    if not 1970 <= first_day.year <= 9000:
        raise CalendarError("the first day must be between the years 1970 and 9000")
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(UTC)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//timetable-generator//timetabler//EN",
        "CALSCALE:GREGORIAN",
    ]
    for placed in timetable:
        lesson, slot = placed.lesson, problem.slot_of[placed.slot]
        if slot.day.lower() not in WEEKDAYS:
            raise CalendarError(f"'{slot.day}' is not a weekday, so it has no date")
        day = first_day + timedelta((WEEKDAYS.index(slot.day.lower()) - first_day.weekday()) % 7)
        start, end = parse_time(slot.start), parse_time(slot.end)
        course = problem.course_of[lesson.course]
        teacher = problem.teacher_of[placed.teacher]
        about = f"{lesson.course}\nSection: {lesson.section}\nTeacher: {teacher.name}"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{_uid(lesson)}",
            f"DTSTAMP:{stamp:%Y%m%dT%H%M%S}Z",
            f"DTSTART:{_local(day, start)}",
            f"DTEND:{_local(day, end)}",
            f"RRULE:FREQ=WEEKLY;COUNT={weeks}",
            f"SUMMARY:{_text(f'{course.name} ({lesson.kind.lower()})')}",
            f"LOCATION:{_text(placed.room)}",
            f"DESCRIPTION:{_text(about)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(f"{_fold(line)}\r\n" for line in lines)


def _uid(lesson):
    """The same lesson keeps its id, so importing a newer file moves it and does not copy it."""
    key = "\0".join((lesson.section, lesson.course, lesson.kind))
    return f"{hashlib.sha256(key.encode()).hexdigest()[:32]}@timetabler"


def _local(day, minutes):
    return f"{day:%Y%m%d}T{minutes // 60:02}{minutes % 60:02}00"


def _text(value):
    """Escape a TEXT value; other control characters are not allowed in one at all."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(c for c in value if c in "\n\t" or (c >= " " and c != "\x7f"))
    for plain, escaped in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        value = value.replace(plain, escaped)
    return value


def _fold(line):
    """No line above 75 bytes; a continuation starts with a space. Characters stay whole."""
    parts, part, size = [], "", 0
    for char in line:
        width = len(char.encode())
        if size + width > 75:
            parts.append(part)
            part, size = " ", 1
        part, size = part + char, size + width
    return "\r\n".join([*parts, part])
