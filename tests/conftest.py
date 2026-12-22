from dataclasses import replace

import pytest
from builders import FACULTY

from timetabler.model import load
from timetabler.search import search


@pytest.fixture(scope="session")
def faculty():
    return load(FACULTY)


@pytest.fixture(scope="session")
def ten_rooms(faculty):
    """The faculty with only 10 of its 14 lecture rooms: the fewest that can hold 195 lectures."""
    lecture = [r for r in faculty.rooms if r.kind == "Lecture"][:10]
    labs = [r for r in faculty.rooms if r.kind == "Lab"]
    return replace(faculty, rooms=tuple(lecture + labs))


@pytest.fixture(scope="session")
def found(faculty):
    """One complete faculty timetable, shared by the tests that only need some valid one."""
    return list(search(faculty, seed=0).timetable)
