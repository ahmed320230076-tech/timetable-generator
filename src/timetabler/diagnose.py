"""Why there can be no timetable, in names and numbers.

Every reason here is a count that no timetable can get around, so it is a proof. The counts are
necessary, not sufficient: finding no reason does not mean a timetable exists.
"""

from collections import Counter

from timetabler.records import KINDS


def diagnose(problem, keep_days_off=True):
    """Return the proofs of impossibility that were found (an empty list: none found)."""
    return [
        *_crowded_sections(problem),
        *_too_few_rooms(problem),
        *_too_few_teacher_hours(problem, keep_days_off, problem.teachers),
    ]


def irreplaceable(problem, keep_days_off=True):
    """Teachers without whom the teacher hours no longer suffice.

    Empty if they do not suffice even with everyone, because then no single person is the reason.
    """
    if _too_few_teacher_hours(problem, keep_days_off, problem.teachers):
        return []
    return [
        teacher
        for teacher in problem.teachers
        if _too_few_teacher_hours(
            problem, keep_days_off, [t for t in problem.teachers if t is not teacher]
        )
    ]


def _crowded_sections(problem):
    lessons = Counter(lesson.section for lesson in problem.lessons)
    return [
        f"{section.id} has {lessons[section.id]} lessons a week, but there are only "
        f"{len(problem.slots)} time slots"
        for section in problem.sections
        if lessons[section.id] > len(problem.slots)
    ]


def _too_few_rooms(problem):
    """For each kind, lessons of at least n students can only use rooms of at least n seats."""
    reasons = []
    for kind in KINDS:
        sizes = [
            problem.section_of[lesson.section].students
            for lesson in problem.lessons
            if lesson.kind == kind
        ]
        worst = None
        for size in sorted(set(sizes)):
            need = sum(n >= size for n in sizes)
            rooms = sum(r.kind == kind and r.seats >= size for r in problem.rooms)
            short = need - rooms * len(problem.slots)
            if short > 0 and (worst is None or short > worst[0]):
                worst = short, size, need, rooms
        if worst:
            _, size, need, rooms = worst
            reasons.append(
                f"{need} {kind.lower()} lessons have {size} students or more, but the {rooms} "
                f"{kind.lower()} rooms with {size} seats or more offer only "
                f"{rooms * len(problem.slots)} places in {len(problem.slots)} time slots"
            )
    return reasons


def _free_slots(problem, keep_days_off, teacher):
    return sum(not (keep_days_off and slot.day == teacher.day_off) for slot in problem.slots)


def _too_few_teacher_hours(problem, keep_days_off, teachers):
    short, courses, people = shortfall(problem, keep_days_off, teachers)
    if not short:
        return []
    lessons = sum(lesson.course in courses for lesson in problem.lessons)
    free_slots = sum(_free_slots(problem, keep_days_off, t) for t in people)
    who = (
        f"only {', '.join(t.name for t in people)} can teach them, with {free_slots} free slots "
        "together" if people else "nobody can teach them"
    )  # fmt: skip
    return [f"{', '.join(courses)}: {lessons} lessons a week, but {who}"]


def shortfall(problem, keep_days_off, teachers):
    """Maximum flow from courses (their lessons) to teachers (their free slots).

    Returns (lessons that find no teacher hour, courses, people). If not every lesson gets
    through, the courses still reachable from unserved ones form a group that needs more hours
    than all the people qualified for any of them have (the minimum cut).
    """
    need = Counter(lesson.course for lesson in problem.lessons)
    hours = {t.id: _free_slots(problem, keep_days_off, t) for t in teachers}
    qualified = {c: [t.id for t in teachers if c in t.courses] for c in need}
    given = {}  # (course, teacher) -> lessons assigned
    used = Counter()
    unserved = dict(need)

    def reach(start):
        """Breadth-first search for a free teacher; returns (teacher or None, parents)."""
        parent = {("course", c): None for c in start}
        queue = list(parent)
        for side, name in queue:  # the list grows while we walk it
            if side == "course":
                for t in qualified[name]:
                    if ("teacher", t) not in parent:
                        parent["teacher", t] = (side, name)
                        queue.append(("teacher", t))
            else:
                if used[name] < hours[name]:
                    return name, parent
                for (c, t), count in given.items():
                    if t == name and count and ("course", c) not in parent:
                        parent["course", c] = (side, name)
                        queue.append(("course", c))
        return None, parent

    while any(unserved.values()):
        free, parent = reach([c for c in need if unserved[c]])
        if free is None:
            break
        path, node = [], ("teacher", free)
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()  # course, teacher, course, teacher, ...
        first = path[0][1]
        amount = min(unserved[first], hours[free] - used[free])
        for k in range(1, len(path) - 1, 2):
            amount = min(amount, given[path[k + 1][1], path[k][1]])
        for k in range(0, len(path), 2):
            course, teacher = path[k][1], path[k + 1][1]
            given[course, teacher] = given.get((course, teacher), 0) + amount
            if k:
                given[course, path[k - 1][1]] -= amount
        unserved[first] -= amount
        used[free] += amount

    short = sum(unserved.values())
    if not short:
        return 0, [], []
    _, parent = reach([c for c in need if unserved[c]])
    courses = [c for c in need if ("course", c) in parent]
    people = [t for t in teachers if ("teacher", t.id) in parent]
    return short, courses, people
