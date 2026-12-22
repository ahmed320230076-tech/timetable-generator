"""What the solvers work on: the problem as numbers, and who is busy when.

Lessons, slots, teachers and sections are positions in the Problem's tuples. Pinned lessons are
not movable: they only remove possibilities from the others.
"""

from bisect import bisect_left

from timetabler.check import check
from timetabler.records import KINDS, Placed, Unsolvable


class Space:
    def __init__(self, problem, keep_days_off=True, pinned=()):
        self.problem = problem
        self.keep_days_off = keep_days_off
        self.pinned = tuple(pinned)
        broken = check(problem, self.pinned, keep_days_off, complete=False)
        if broken:
            raise ValueError(f"the pinned lessons break a rule: {broken[0]}")

        lessons, slots = problem.lessons, problem.slots
        section_index = {section.id: s for s, section in enumerate(problem.sections)}
        self.index = {lesson: e for e, lesson in enumerate(lessons)}
        self.slot_index = {slot.id: t for t, slot in enumerate(slots)}
        self.teacher_index = {teacher.id: i for i, teacher in enumerate(problem.teachers)}
        self.section = [section_index[lesson.section] for lesson in lessons]
        self.kind = [KINDS.index(lesson.kind) for lesson in lessons]
        self.off = [[slot.day == teacher.day_off for slot in slots] for teacher in problem.teachers]
        fixed = {self.index[placed.lesson] for placed in self.pinned}
        self.movable = [e for e in range(len(lessons)) if e not in fixed]

        # Room sizes matter only through the distinct seat counts ("levels") of each kind: a
        # lesson of level l needs one of the rooms of level l or higher.
        self.seats = [sorted({r.seats for r in problem.rooms if r.kind == k}) for k in KINDS]
        self.level = [
            bisect_left(self.seats[self.kind[e]], problem.section_of[lesson.section].students)
            for e, lesson in enumerate(lessons)
        ]
        self.spare = [
            [
                [sum(r.kind == k and r.seats >= seats for r in problem.rooms) for seats in levels]
                for _ in slots
            ]
            for k, levels in zip(KINDS, self.seats)
        ]
        taken_section, taken_teacher = set(), set()
        for placed in self.pinned:
            t = self.slot_index[placed.slot]
            taken_section.add((section_index[placed.lesson.section], t))
            taken_teacher.add((self.teacher_index[placed.teacher], t))
            k = KINDS.index(placed.lesson.kind)
            for level, seats in enumerate(self.seats[k]):
                self.spare[k][t][level] -= problem.room_of[placed.room].seats >= seats

        # options[e] = every (slot, teacher) the hard rules allow for a movable lesson e.
        self.options = [[] for _ in lessons]
        for e in self.movable:
            if self.level[e] == len(self.seats[self.kind[e]]):
                continue
            course = lessons[e].course
            qualified = [i for i, x in enumerate(problem.teachers) if course in x.courses]
            self.options[e] = [
                (t, i)
                for t in range(len(slots))
                for i in qualified
                if (self.section[e], t) not in taken_section
                and (i, t) not in taken_teacher
                and not (keep_days_off and self.off[i][t])
            ]

    def require_possible(self):
        """Stop at once, with the reason, if some lesson can never be placed."""
        for e in self.movable:
            lesson = self.problem.lessons[e]
            qualified = [t for t in self.problem.teachers if lesson.course in t.courses]
            if not qualified:
                raise Unsolvable(f"{lesson}: nobody can teach {lesson.course}")
            if self.level[e] == len(self.seats[self.kind[e]]):
                students = self.problem.section_of[lesson.section].students
                raise Unsolvable(
                    f"{lesson}: no {lesson.kind.lower()} room has {students} seats or more"
                )
            days = set(self.problem.days)
            if self.keep_days_off and all(days <= {t.day_off} for t in qualified):
                raise Unsolvable(f"{lesson}: everyone who can teach it is off on every day")


class Board:
    """The current placement of the movable lessons."""

    def __init__(self, space):
        self.space = space
        slots = len(space.problem.slots)
        self.at = [None] * len(space.problem.lessons)  # (slot, teacher)
        self.section = [None] * (len(space.problem.sections) * slots)  # lesson
        self.teacher = [None] * (len(space.problem.teachers) * slots)  # lesson
        self.spare = [[list(levels) for levels in kind] for kind in space.spare]
        self.users = [[[] for _ in range(slots)] for _ in KINDS]
        self.slots = slots

    def full_level(self, e, t):
        """The highest level without a spare room that lesson e would need at t, or -1."""
        spare = self.spare[self.space.kind[e]][t]
        for level in range(self.space.level[e], -1, -1):
            if spare[level] <= 0:
                return level
        return -1

    def free(self, e, t, i):
        return (
            self.section[self.space.section[e] * self.slots + t] is None
            and self.teacher[i * self.slots + t] is None
            and self.full_level(e, t) < 0
        )

    def add(self, e, t, i):
        kind = self.space.kind[e]
        self.at[e] = (t, i)
        self.section[self.space.section[e] * self.slots + t] = e
        self.teacher[i * self.slots + t] = e
        spare = self.spare[kind][t]
        for level in range(self.space.level[e] + 1):
            spare[level] -= 1
        self.users[kind][t].append(e)

    def remove(self, e):
        kind = self.space.kind[e]
        t, i = self.at[e]
        self.at[e] = None
        self.section[self.space.section[e] * self.slots + t] = None
        self.teacher[i * self.slots + t] = None
        spare = self.spare[kind][t]
        for level in range(self.space.level[e] + 1):
            spare[level] += 1
        self.users[kind][t].remove(e)

    def timetable(self, at=None):
        """Pinned lessons and the placed ones; rooms are still empty for the latter."""
        problem = self.space.problem
        return list(self.space.pinned) + [
            Placed(problem.lessons[e], problem.slots[spot[0]].id, "", problem.teachers[spot[1]].id)
            for e, spot in enumerate(self.at if at is None else at)
            if spot is not None
        ]
