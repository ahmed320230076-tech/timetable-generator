"""The best possible timetable, or a proof of how good one could be, with OR-Tools CP-SAT.

x[e, t, i] says that lesson e is at slot t with teacher i. For every section and day exactly one
pattern (a mask of busy slots) is chosen, and it costs what the score's own table says.
With more than one worker the timetable may differ between runs; the proven numbers do not.
"""

import math
from dataclasses import dataclass

from timetabler.check import check
from timetabler.records import Placed
from timetabler.rooms import assign_rooms
from timetabler.score import Weights, day_positions, day_table, even_share, score
from timetabler.space import Space


@dataclass(frozen=True)
class ExactResult:
    timetable: tuple[Placed, ...]  # empty if none was found
    points: int | None
    bound: int | None  # proven: no complete timetable has fewer points
    optimal: bool
    impossible: bool  # proven: no complete timetable exists


def exact(
    problem,
    start=(),
    keep_days_off=True,
    pinned=(),
    weights=Weights(),  # noqa: B008 (frozen)
    time_limit=60.0,
    workers=2,
    seed=0,
):
    """Minimise the points. `start` is a timetable to begin from and to fall back on."""
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        raise ImportError(
            'the exact solver needs OR-Tools: pip install "timetable-generator[exact]"'
        ) from None

    space = Space(problem, keep_days_off, pinned)
    nothing = ExactResult((), None, None, False, True)
    if any(not space.options[e] for e in space.movable):
        return nothing

    model = cp_model.CpModel()
    x = {
        (e, t, i): model.new_bool_var(f"x{e}_{t}_{i}")
        for e in space.movable
        for t, i in space.options[e]
    }
    per_lesson, per_teacher, per_section, per_room = {}, {}, {}, {}
    for (e, t, i), var in x.items():
        per_lesson.setdefault(e, []).append(var)
        per_teacher.setdefault((i, t), []).append(var)
        per_section.setdefault((space.section[e], t), []).append(var)
        for level in range(space.level[e] + 1):
            per_room.setdefault((space.kind[e], t, level), []).append(var)
    for group in per_lesson.values():
        model.add_exactly_one(group)
    for group in per_teacher.values():
        model.add_at_most_one(group)
    for (kind, t, level), group in per_room.items():
        if len(group) > space.spare[kind][t][level]:
            model.add(sum(group) <= space.spare[kind][t][level])

    where, widths = day_positions(problem)
    for placed in pinned:  # a pinned lesson keeps its section busy
        key = (space.section[space.index[placed.lesson]], space.slot_index[placed.slot])
        per_section.setdefault(key, []).append(1)
    cost = [weights.day_off * var for (e, t, i), var in x.items() if space.off[i][t]]
    cost += [
        weights.day_off * space.off[space.teacher_index[p.teacher]][space.slot_index[p.slot]]
        for p in pinned
    ]
    for s, _ in enumerate(problem.sections):
        share = even_share(space.section.count(s), len(widths))
        for d, width in enumerate(widths):
            table = day_table(width, share, weights)
            pattern = [model.new_bool_var(f"p{s}_{d}_{m}") for m in range(1 << width)]
            model.add_exactly_one(pattern)
            for t, slot in enumerate(problem.slots):
                day, position = where[slot.id]
                if day == d:
                    model.add(
                        sum(per_section.get((s, t), []))
                        == sum(p for m, p in enumerate(pattern) if m >> position & 1)
                    )
            cost += [table[m] * p for m, p in enumerate(pattern) if table[m]]
    model.minimize(sum(cost))

    spot = {p.lesson: (p.slot, p.teacher) for p in start}
    for (e, t, i), var in x.items():
        lesson = problem.lessons[e]
        if lesson in spot:
            here = (problem.slots[t].id, problem.teachers[i].id)
            model.add_hint(var, spot[lesson] == here)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = seed
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        return nothing
    if status == cp_model.MODEL_INVALID:
        raise RuntimeError(f"CP-SAT rejected the model: {model.validate()}")

    timetable, points = (), None
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        chosen = list(pinned) + [
            Placed(problem.lessons[e], problem.slots[t].id, "", problem.teachers[i].id)
            for (e, t, i), var in x.items()
            if solver.value(var)
        ]
        timetable = tuple(assign_rooms(problem, chosen, pinned))
        points = score(problem, timetable, weights).points
    if _usable(problem, start, keep_days_off, pinned):
        timetable, points = _not_worse(problem, weights, (timetable, points), tuple(start))
    bound = max(0, math.ceil(solver.best_objective_bound - 1e-6))
    optimal = points is not None and (status == cp_model.OPTIMAL or bound >= points)
    return ExactResult(timetable, points, points if optimal else bound, optimal, False)


def _usable(problem, start, keep_days_off, pinned):
    """May `start` be handed back? Only if it is complete, valid and respects the pins."""
    return bool(start) and set(pinned) <= set(start) and not check(problem, start, keep_days_off)


def _not_worse(problem, weights, found, start):
    """A short time limit can end with something worse than what the solver was given."""
    given = score(problem, start, weights).points
    if found[1] is None or given < found[1]:
        return start, given
    return found
