"""The things a timetable is about. All frozen, all referring to each other by id."""

from dataclasses import dataclass
from functools import cached_property

KINDS = ("Lecture", "Lab")


class LoadError(ValueError):
    """Everything that is wrong with the input files, not only the first thing."""

    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = list(errors)


class Unsolvable(ValueError):
    """A lesson that no timetable could ever hold, said in one sentence."""


@dataclass(frozen=True)
class Slot:
    id: str
    day: str
    start: str
    end: str

    def __str__(self):
        return f"{self.day} {self.start}"


@dataclass(frozen=True)
class Course:
    id: str
    name: str
    credits: int
    kinds: tuple[str, ...]


@dataclass(frozen=True)
class Teacher:
    id: str
    name: str
    courses: tuple[str, ...]
    day_off: str | None


@dataclass(frozen=True)
class Room:
    id: str
    kind: str
    seats: int


@dataclass(frozen=True)
class Section:
    id: str
    students: int
    courses: tuple[str, ...]


@dataclass(frozen=True)
class Lesson:
    """One class a week."""

    section: str
    course: str
    kind: str

    def __str__(self):
        return f"{self.section}, {self.course} {self.kind.lower()}"


@dataclass(frozen=True)
class Placed:
    """A lesson with its time, room and teacher (the last three are ids)."""

    lesson: Lesson
    slot: str
    room: str
    teacher: str


@dataclass(frozen=True)
class Problem:
    """Tuples keep the order of the files, so that the same seed gives the same result.

    Only the slots are sorted: days as they first appear, within a day by the clock.
    """

    slots: tuple[Slot, ...]
    courses: tuple[Course, ...]
    teachers: tuple[Teacher, ...]
    rooms: tuple[Room, ...]
    sections: tuple[Section, ...]
    lessons: tuple[Lesson, ...]
    warnings: tuple[str, ...] = ()

    @cached_property
    def days(self):
        return tuple(dict.fromkeys(slot.day for slot in self.slots))

    @cached_property
    def slot_of(self):
        return {slot.id: slot for slot in self.slots}

    @cached_property
    def course_of(self):
        return {course.id: course for course in self.courses}

    @cached_property
    def teacher_of(self):
        return {teacher.id: teacher for teacher in self.teachers}

    @cached_property
    def room_of(self):
        return {room.id: room for room in self.rooms}

    @cached_property
    def section_of(self):
        return {section.id: section for section in self.sections}
