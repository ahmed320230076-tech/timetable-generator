"""The independent checker: one sentence for every broken rule of a timetable.

It shares no code with the solvers or the score. A mistake there cannot hide here.
Time slots never overlap, because the loader refuses them.
"""

from collections import Counter

from timetabler.records import Lesson


def check(problem, timetable, keep_days_off=False, complete=True):
    """Return the broken rules; an empty list means the timetable is valid.

    `keep_days_off` makes the teachers' free days a rule. `complete=False` allows lessons to be
    absent, for judging a part of a timetable such as the pinned lessons.
    """
    broken = []
    required = [
        Lesson(section.id, course, kind)
        for section in problem.sections
        for course in section.courses
        for kind in problem.course_of[course].kinds
    ]
    times = Counter(placed.lesson for placed in timetable)

    if complete:
        broken += [
            f"{lesson}: missing from the timetable" for lesson in required if not times[lesson]
        ]
    wanted = set(required)
    for lesson, count in times.items():
        if lesson not in wanted:
            broken.append(f"{lesson}: not a lesson that any section takes")
        elif count > 1:
            broken.append(f"{lesson}: in the timetable {count} times")

    busy_sections, busy_teachers, busy_rooms = set(), set(), set()
    for placed in timetable:
        lesson = placed.lesson
        slot = problem.slot_of.get(placed.slot)
        room = problem.room_of.get(placed.room)
        teacher = problem.teacher_of.get(placed.teacher)
        section = problem.section_of.get(lesson.section)

        def say(text, lesson=lesson):
            broken.append(f"{lesson}: {text}")

        if slot is None:
            say(f"unknown time slot {placed.slot}")
        if room is None:
            say(f"unknown room {placed.room}")
        if teacher is None:
            say(f"unknown teacher {placed.teacher}")

        if slot is not None:
            if (lesson.section, slot.id) in busy_sections:
                say(f"the section already has a lesson on {slot}")
            busy_sections.add((lesson.section, slot.id))
        if slot is not None and teacher is not None:
            if (teacher.id, slot.id) in busy_teachers:
                say(f"{teacher.name} already teaches on {slot}")
            busy_teachers.add((teacher.id, slot.id))
        if slot is not None and room is not None:
            if (room.id, slot.id) in busy_rooms:
                say(f"room {room.id} is already taken on {slot}")
            busy_rooms.add((room.id, slot.id))

        if teacher is not None and lesson.course not in teacher.courses:
            say(f"{teacher.name} is not qualified for {lesson.course}")
        if room is not None and room.kind != lesson.kind:
            say(f"room {room.id} is a {room.kind.lower()} room")
        if room is not None and section is not None and room.seats < section.students:
            say(f"room {room.id} has {room.seats} seats for {section.students} students")
        if keep_days_off and teacher is not None and slot is not None:
            if slot.day == teacher.day_off:
                say(f"{teacher.name} does not teach on {slot.day}")
    return broken
