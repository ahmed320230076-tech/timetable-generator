"""The calendar, read back by a small reader written from RFC 5545, and its command."""

import re
from datetime import date, datetime, timedelta, timezone

import pytest
from builders import good, small, small_files

from timetabler.cli import main
from timetabler.clock import parse_time
from timetabler.ics import CalendarError, lessons_of, to_ics
from timetabler.model import load_files
from timetabler.timetable_csv import to_csv

STAMP = datetime(2026, 1, 2, 3, 4, 5)
SUNDAY = date(2026, 9, 20)
LONG = "Ünïcode, semi; back\\slash " + "Çalışma ağları " * 8


def events(text):
    """Unfold, split into events, undo the escapes. Strict about line ends and lengths."""
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    for line in text.encode().split(b"\r\n"):
        assert len(line) <= 75
        line.decode()  # a character cut in half would fail here
    lines = text.replace("\r\n ", "").split("\r\n")[:-1]
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert "VERSION:2.0" in lines and any(line.startswith("PRODID:") for line in lines)
    found, event = [], None
    for line in lines:
        name, _, value = line.partition(":")
        if line == "BEGIN:VEVENT":
            event = {}
        elif line == "END:VEVENT":
            found.append(event)
            event = None
        elif event is not None:
            assert name not in event
            if name in ("SUMMARY", "LOCATION", "DESCRIPTION"):
                assert not re.search(r"(?<!\\)(\\\\)*[;,]", value), "not escaped"
                value = re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value)
            event[name] = value
    return found


def named():
    texts = small_files()
    texts["Courses.csv"] = texts["Courses.csv"].replace("Name of MATH", f'"{LONG}"')
    return load_files(texts)


def test_one_weekly_event_for_each_lesson_passed_in():
    problem = named()
    first, second = events(to_ics(problem, good()[:2], SUNDAY, 14, STAMP))
    assert first["SUMMARY"] == f"{LONG.strip()} (lecture)"
    assert first["LOCATION"] == "L2"
    assert first["DESCRIPTION"] == "MATH\nSection: A\nTeacher: Ada"
    assert first["DTSTART"] == "20260920T090000" and first["DTEND"] == "20260920T100000"
    assert second["DTSTART"] == "20260920T100000"
    assert first["RRULE"] == "FREQ=WEEKLY;COUNT=14"
    assert first["DTSTAMP"] == "20260102T030405Z"


def test_a_stamp_with_a_zone_is_written_in_utc():
    stamp = STAMP.replace(tzinfo=timezone(timedelta(hours=2)))
    assert events(to_ics(small(), good()[:1], SUNDAY, 1, stamp))[0]["DTSTAMP"] == "20260102T010405Z"


@pytest.mark.parametrize("first_day", [SUNDAY + timedelta(n) for n in range(7)])
def test_the_first_date_has_the_weekday_of_the_slot_and_is_not_before_the_first_day(first_day):
    problem = small()
    monday = good()[0].__class__(good()[0].lesson, "TS3", "L2", "T1")
    for placed, weekday in ((good()[0], 6), (monday, 0)):
        start = events(to_ics(problem, [placed], first_day, 2, STAMP))[0]["DTSTART"]
        day = datetime.strptime(start, "%Y%m%dT%H%M%S").date()
        assert day.weekday() == weekday and 0 <= (day - first_day).days < 7


def test_a_lesson_keeps_its_uid_when_it_moves_and_lessons_differ():
    problem = small()
    before = events(to_ics(problem, good(), SUNDAY, 14, STAMP))
    moved = [p.__class__(p.lesson, "TS5", p.room, p.teacher) for p in good()]
    after = events(to_ics(problem, moved, SUNDAY, 10, STAMP))
    assert [e["UID"] for e in before] == [e["UID"] for e in after]
    assert len({e["UID"] for e in before}) == len(before)


def test_a_line_break_in_a_name_cannot_add_lines():
    texts = small_files()
    texts["Courses.csv"] = texts["Courses.csv"].replace("Name of MATH", '"a\r\nEND:VEVENT\x07b"')
    (event,) = events(to_ics(load_files(texts), good()[:1], SUNDAY, 1, STAMP))
    assert event["SUMMARY"] == "a\nEND:VEVENTb (lecture)"


@pytest.mark.parametrize(
    "text, minutes",
    [("9:00 AM", 540), ("13:30", 810), ("12:00 AM", 0), ("12:30 PM", 750), ("2:00pm", 840),
     ("00:05", 5), ("11:59 p.m.", 1439)],
)  # fmt: skip
def test_both_ways_of_writing_a_time(text, minutes):
    assert parse_time(text) == minutes


@pytest.mark.parametrize("text", ["9", "9h00", "25:00", "13:00 PM", "0:30 AM", "9:60", "", "٩:00"])
def test_any_other_time_is_a_clear_error(text):
    with pytest.raises(ValueError, match="cannot read the time"):
        parse_time(text)


def test_what_cannot_be_dated_is_refused():
    with pytest.raises(CalendarError, match="weeks"):
        to_ics(small(), good(), SUNDAY, 0, STAMP)
    with pytest.raises(CalendarError, match="years"):
        to_ics(small(), good(), date(9999, 12, 31), 1, STAMP)
    texts = small_files()
    texts["TimeSlots.csv"] = texts["TimeSlots.csv"].replace("Sunday", "Day 1")
    with pytest.raises(CalendarError, match="not a weekday"):
        to_ics(load_files(texts), good()[:1], SUNDAY, 1, STAMP)


def test_one_section_teacher_or_room_is_chosen():
    problem = small()
    assert lessons_of(problem, good(), "section", "A") == good()[:3]
    assert lessons_of(problem, good(), "teacher", "T3") == good()[3:]
    assert lessons_of(problem, good(), "room", "L2") == good()[:2]
    with pytest.raises(CalendarError, match="there is no room T1"):
        lessons_of(problem, good(), "room", "T1")
    with pytest.raises(CalendarError, match="has no lessons"):
        lessons_of(problem, good(), "teacher", "T2")


def command(tmp_path, *extra, timetable=None, slots=None):
    texts = small_files()
    if slots:
        texts["TimeSlots.csv"] = texts["TimeSlots.csv"].replace(*slots)
    for name, text in texts.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    week = tmp_path / "week.csv"
    week.write_text(to_csv(small(), good() if timetable is None else timetable), encoding="utf-8")
    out = tmp_path / "my.ics"
    arguments = ["calendar", str(tmp_path), str(week), "--first-day", "2026-09-20"]
    return main([*arguments, "--weeks", "14", "-o", str(out), *extra]), out


def test_the_command_writes_the_calendar_of_one_teacher(tmp_path, capsys):
    code, out = command(tmp_path, "--teacher", "T1")
    assert code == 0 and "3 weekly events" in capsys.readouterr().out
    assert len(events(out.read_bytes().decode())) == 3


def test_the_command_refuses_a_broken_timetable(tmp_path, capsys):
    twice = good() + [good()[0]]
    code, out = command(tmp_path, "--section", "A", timetable=twice)
    assert code == 1 and not out.exists()
    assert "2 times" in capsys.readouterr().out


def test_the_command_says_what_it_cannot_use(tmp_path, capsys):
    code, out = command(tmp_path, "--room", "L9")
    assert code == 2 and not out.exists()
    assert capsys.readouterr().err.endswith("error: there is no room L9\n")
    code, out = command(tmp_path, "--room", "L2", slots=("9:00,", "nine,"))
    assert code == 2 and "cannot read the time 'nine'" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        command(tmp_path, "--room", "L2", "--section", "A")
    with pytest.raises(SystemExit):
        command(tmp_path, "--room", "L2", "--first-day", "20.9.2026")
    assert "not a date like 2026-09-20" in capsys.readouterr().err
