import pytest
from builders import good, placed, small

from timetabler.records import LoadError
from timetabler.timetable_csv import parse_timetable, read_timetable, to_csv, write_timetable

HEADER = (
    "SectionID,CourseID,CourseName,Type,Day,StartTime,EndTime,TimeSlotID,RoomID,"
    "InstructorID,InstructorName"
)


def test_what_is_written_reads_back(tmp_path):
    path = tmp_path / "t.csv"
    write_timetable(path, small(), good()[::-1])
    assert sorted(read_timetable(path), key=str) == sorted(good(), key=str)
    assert b"\r" not in path.read_bytes()


def test_the_columns_and_the_order():
    lines = to_csv(small(), good()[::-1]).splitlines()
    assert lines[0] == HEADER
    assert lines[1] == "A,MATH,Name of MATH,Lecture,Sunday,9:00,10:00,TS0,L2,T1,Ada"
    assert [line.split(",")[0] for line in lines[1:]] == ["A", "B", "A", "A"]


def test_only_the_id_columns_and_type_are_needed():
    text = "InstructorID,RoomID,TimeSlotID,Type,CourseID,SectionID\nT1,L2,TS0,Lecture,MATH,A\n"
    assert parse_timetable(text) == [placed("A", "MATH", "Lecture", "TS0", "L2", "T1")]


def test_bad_files_are_refused(tmp_path):
    with pytest.raises(LoadError, match="missing column RoomID"):
        parse_timetable("SectionID,CourseID,Type,TimeSlotID,InstructorID\n")
    with pytest.raises(LoadError, match="line 2: unknown Type 'Lesson'"):
        parse_timetable("SectionID,CourseID,Type,TimeSlotID,RoomID,InstructorID\nA,B,Lesson,1,2,3")
    path = tmp_path / "t.csv"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(LoadError, match="t.csv: not a UTF-8 text file"):
        read_timetable(path)
