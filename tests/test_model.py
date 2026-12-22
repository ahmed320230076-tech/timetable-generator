import time

import pytest
from builders import FACULTY, files, placed, small, small_files

from timetabler.check import check
from timetabler.model import FILES, LoadError, load, load_files
from timetabler.records import Lesson


def errors_of(texts):
    with pytest.raises(LoadError) as caught:
        load_files(texts)
    return caught.value.errors


def test_faculty_data_loads(faculty):
    kinds = [lesson.kind for lesson in faculty.lessons]
    assert (len(faculty.sections), kinds.count("Lecture"), kinds.count("Lab")) == (41, 195, 146)
    assert (len(faculty.slots), len(faculty.teachers)) == (20, 56)
    assert [sum(r.kind == k for r in faculty.rooms) for k in ("Lecture", "Lab")] == [14, 42]
    # qualifications for courses that do not exist are reported but do not stop anything
    assert any("BIF411" in warning for warning in faculty.warnings)


def test_names_with_spaces_after_the_commas_are_trimmed(faculty):
    """Defect of the original: "MTH111, ACM215" left 85 classes without a teacher."""
    assert all(c == c.strip() for teacher in faculty.teachers for c in teacher.courses)
    teacher = faculty.teacher_of["T03"]
    assert {"MTH111", "ACM215", "CSC321"} <= set(teacher.courses)
    for lesson in faculty.lessons:
        assert any(lesson.course in t.courses for t in faculty.teachers), lesson


def test_every_field_is_trimmed():
    texts = small_files()
    texts["Sections.csv"] = 'SectionID , StudentCount, Courses\n A , 25 ," MATH ,  PHYS "\n'
    problem = load_files(texts)
    assert problem.sections[0].id == "A"
    assert problem.sections[0].courses == ("MATH", "PHYS")


def test_more_than_16_slots_on_one_day_are_an_error():
    """The points of a day are a table with 2 to the power of its slots entries."""
    texts = small_files()
    texts["TimeSlots.csv"] = files(slots=(16, 16))["TimeSlots.csv"]
    assert len(load_files(texts).slots) == 32
    texts["TimeSlots.csv"] = files(slots=(19, 17, 2))["TimeSlots.csv"]
    assert errors_of(texts) == [
        "TimeSlots.csv, line 18: more than 16 time slots on Sunday",
        "TimeSlots.csv, line 37: more than 16 time slots on Monday",
    ]


def test_a_very_long_course_list_is_checked_quickly():
    """About as many names as one CSV field can hold: comparing each with each takes seconds."""
    names = [f"{n:x}" for n in range(25_000)]
    texts = small_files()
    texts["Courses.csv"] += "".join(f"{name},N,2,Lecture\n" for name in names)
    texts["Sections.csv"] += f'C,5,"{",".join([*names, "0"])}"\n'
    began = time.perf_counter()
    assert errors_of(texts) == ["Sections.csv, line 4: course 0 is listed twice"]
    assert time.perf_counter() - began < 2


def test_lessons_follow_the_course_types():
    assert small().lessons == (
        Lesson("A", "MATH", "Lecture"),
        Lesson("A", "PHYS", "Lecture"),
        Lesson("A", "PHYS", "Lab"),
        Lesson("B", "MATH", "Lecture"),
    )
    assert small().teachers[1].day_off == "Monday"
    assert small().teachers[0].day_off is None


def test_bom_and_crlf_and_blank_lines_are_fine(tmp_path):
    for name, text in small_files().items():
        dressed = "\ufeff" + text.replace("\n", "\r\n") + ",,,\r\n\r\n"
        (tmp_path / name).write_bytes(dressed.encode("utf-8"))
    assert load(tmp_path) == small()
    assert load_files({n: "\ufeff" + t for n, t in small_files().items()}) == small()


def test_all_problems_of_all_files_are_reported_together():
    texts = small_files()
    del texts["Rooms.csv"]
    texts["TimeSlots.csv"] = "Day,StartTime,EndTime,TimeSlotID\n"
    texts["Courses.csv"] += "CHEM,Chemistry,two,Lecture\nBIO,Biology,2,Seminar\nMATH,Again,2,Lab\n"
    texts["Instructor.csv"] += "T4,Dee,Mornings,MATH\n,Eve,Any time,MATH\n"
    texts["Sections.csv"] += 'C,many,"MATH"\nD,20,"MATH,NOPE,MATH"\nE,20,MATH,PHYS\n'
    assert errors_of(texts) == [
        "TimeSlots.csv: no time slots",
        "Rooms.csv: missing file",
        "Sections.csv, line 6: more values than columns (quote the lists)",
        "Courses.csv, line 4: Credits is not a whole number: 'two'",
        "Courses.csv, line 5: unknown Type 'Seminar' (use Lecture, Lab, Lecture and Lab)",
        "Courses.csv, line 6: CourseID MATH is already used on line 2",
        "Instructor.csv, line 5: unknown PreferredSlots 'Mornings' (Any time, or Not on <day>)",
        "Instructor.csv, line 6: InstructorID is empty",
        "Sections.csv, line 4: StudentCount is not a whole number: 'many'",
        "Sections.csv, line 5: course MATH is listed twice",
        "Sections.csv, line 5: unknown course NOPE",
    ]


@pytest.mark.parametrize("name", FILES)
def test_empty_file_missing_column_and_missing_file(name):
    texts = small_files()
    assert f"{name}: the file is empty" in errors_of({**texts, name: ""})
    header, *rest = texts[name].splitlines()
    shorter = header.rsplit(",", 1)[0]
    column = header.rsplit(",", 1)[1]
    assert f"{name}, line 1: missing column {column}" in errors_of(
        {**texts, name: "\n".join([shorter, *rest])}
    )
    del texts[name]
    assert f"{name}: missing file" in errors_of(texts)


def test_bad_room_and_bad_bytes(tmp_path):
    texts = small_files()
    texts["Rooms.csv"] += "X,Garage,-3\n"
    assert errors_of(texts) == [
        "Rooms.csv, line 6: unknown Type 'Garage' (use Lecture or Lab)",
        "Rooms.csv, line 6: Capacity is not a whole number: '-3'",
    ]
    for name, text in small_files().items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "Rooms.csv").write_bytes(b"RoomID,Type,Capacity\nR\xff,Lab,3\n")
    with pytest.raises(LoadError, match="Rooms.csv: not a UTF-8 text file"):
        load(tmp_path)
    with pytest.raises(LoadError, match="not a folder"):
        load(FACULTY / "nowhere")


def test_warnings_do_not_stop_the_loader():
    texts = files(
        courses=[("MATH", "Lecture"), ("ART", "Lecture"), ("UNUSED", "Lab")],
        teachers=[("T1", "Ada", ("MATH", "GHOST"), None)],
        rooms=[("L1", "Lecture", 80)],
        sections=[("A", 5, ("MATH", "ART"))],
    )
    assert load_files(texts).warnings == (
        "Instructor.csv, line 2: Ada is qualified for courses that "
        "Courses.csv does not list: GHOST",
        "Instructor.csv: nobody can teach ART (Name of ART)",
    )


def slots_file(*rows):
    lines = [f"{day},{start},{end},TS{n}" for n, (day, start, end) in enumerate(rows)]
    return "\n".join(["Day,StartTime,EndTime,TimeSlotID", *lines]) + "\n"


def with_wish(slot_day, wish):
    """small_files() with Monday written as `slot_day` and Bob asking for `wish`."""
    texts = small_files()
    texts["TimeSlots.csv"] = texts["TimeSlots.csv"].replace("Monday", slot_day)
    texts["Instructor.csv"] = texts["Instructor.csv"].replace("Not on Monday", f"Not on {wish}")
    return texts


@pytest.mark.parametrize(
    "slot_day, wish",
    [("monday", "Monday"), ("Mon", "Monday"), ("Monday", "mon"), ("MOND", "MONDAY")],
)
def test_a_weekday_has_one_name_however_it_is_written(slot_day, wish):
    problem = load_files(with_wish(slot_day, wish))
    assert problem.days == ("Sunday", "Monday")
    assert problem.teachers[1].day_off == "Monday" and problem.warnings == ()
    broken = check(problem, [placed("A", "MATH", "Lecture", "TS3", "L2", "T2")], True, False)
    assert broken == ["A, MATH lecture: Bob does not teach on Monday"]


@pytest.mark.parametrize("name", ["Day 1", "Mo", "Monkey"])
def test_other_day_names_stay_as_written_and_are_compared_without_case(name):
    texts = with_wish(name, name.upper())
    texts["TimeSlots.csv"] = texts["TimeSlots.csv"].replace(f"{name},10:", f"{name.lower()},10:")
    problem = load_files(texts)
    assert problem.days == ("Sunday", name)
    assert problem.teachers[1].day_off == name


def test_a_free_day_without_any_time_slot_is_a_warning_and_another_day_an_error():
    assert load_files(with_wish("Monday", "fri")).warnings == (
        "Instructor.csv, line 3: the wish of Bob to keep Friday free changes nothing: "
        "no time slot is on that day",
    )
    assert errors_of(with_wish("Monday", "Someday")) == [
        "Instructor.csv, line 3: unknown PreferredSlots 'Not on Someday' "
        "(Any time, or Not on <day>)"
    ]


@pytest.mark.parametrize(
    "start, end, message",
    [
        (
            "nine",
            "10:00",
            "StartTime: cannot read the time 'nine' (write it like 9:00 AM or 13:30)",
        ),
        ("9:00", "", "EndTime: cannot read the time '' (write it like 9:00 AM or 13:30)"),
        ("9:00 AM", "9:00", "the time slot does not end after it starts"),
        ("1:00 PM", "12:00", "the time slot does not end after it starts"),
    ],
)
def test_times_must_be_times_and_end_after_they_start(start, end, message):
    texts = small_files()
    texts["TimeSlots.csv"] = slots_file(("Sunday", start, end))
    assert errors_of(texts) == [f"TimeSlots.csv, line 2: {message}"]


def test_two_slots_of_one_day_must_not_overlap():
    texts = small_files()
    texts["TimeSlots.csv"] = slots_file(
        ("Sunday", "11:00", "12:00"),
        ("Sunday", "9:00 AM", "13:30"),  # holds both the one above and the one below
        ("Monday", "9:00", "10:00"),
        ("sun", "1:00 PM", "2:00 PM"),
        ("Monday", "10:00", "11:00"),  # begins when the one before ends
    )
    assert errors_of(texts) == [
        "TimeSlots.csv, lines 2 and 3: two time slots on Sunday overlap",
        "TimeSlots.csv, lines 3 and 5: two time slots on Sunday overlap",
    ]


def test_slots_come_out_in_the_order_of_the_week():
    texts = small_files()
    texts["TimeSlots.csv"] = slots_file(
        ("Monday", "1:00 PM", "2:00 PM"),
        ("Sunday", "10:00", "11:00"),
        ("Monday", "9:00 AM", "10:00 AM"),
        ("Sunday", "9:00", "10:00"),
    )
    problem = load_files(texts)
    assert [slot.id for slot in problem.slots] == ["TS2", "TS0", "TS3", "TS1"]
    assert problem.days == ("Monday", "Sunday")
