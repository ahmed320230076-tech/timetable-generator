"""The server behind the page. It keeps nothing: every request brings its own data."""

from datetime import UTC, date, datetime

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from timetabler.clock import parse_time
from timetabler.diagnose import diagnose
from timetabler.ics import MAX_WEEKS, CalendarError, lessons_of, to_ics
from timetabler.model import FILES
from timetabler.records import LoadError, Unsolvable
from timetabler.solve import solve
from timetabler.timetable_csv import to_csv
from timetabler.web import inputs
from timetabler.web.cells import guard

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
LOCAL = ("127.0.0.1", "localhost")


def create_app():
    app = Flask(__name__)
    app.request_class = inputs.InMemory
    app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_FORM_MEMORY_SIZE"] = inputs.MAX_UPLOAD

    @app.before_request
    def local_names_only():
        # A foreign site whose name is made to point here must not be able to use the server.
        if request.host.rsplit(":", 1)[0] not in LOCAL:
            return _refuse(["open the page as http://127.0.0.1 or http://localhost"])

    @app.after_request
    def secure(response):
        response.headers.update(HEADERS)
        return response

    @app.errorhandler(LoadError)
    def unreadable(error):
        return _refuse(error.errors)

    @app.errorhandler(CalendarError)
    def no_calendar(error):
        return _refuse([str(error)])

    @app.errorhandler(RequestEntityTooLarge)
    def too_big(error):
        return _refuse(["the upload is too big: at most 2 MB in all"], 413)

    @app.errorhandler(Exception)
    def failed(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("request failed")
        return _refuse(["the server failed; its terminal says why"], 500)

    app.add_url_rule("/", view_func=lambda: render_template("index.html"), endpoint="page")
    app.add_url_rule("/favicon.ico", view_func=lambda: ("", 204), endpoint="icon")
    app.add_url_rule("/sample/<name>", view_func=_sample)
    app.add_url_rule("/api/solve", view_func=_solve, methods=["POST"])
    app.add_url_rule("/api/calendar", view_func=_calendar, methods=["POST"])
    return app


def _refuse(errors, status=400):
    return jsonify(errors=errors), status


def _sample(name):
    """One of the five files of the sample, to see what such a file looks like."""
    if name not in FILES:
        abort(404)
    folder = inputs.sample_folder()
    return send_from_directory(folder, name, as_attachment=True, mimetype="text/csv")


def _solve():
    inputs.only(
        request, "sample", "seed", "steps", "keep_days_off", "pinned", files=("files",)
    )  # fmt: skip
    seed = inputs.number(request, "seed", 0, -(10**9), 10**9)
    steps = inputs.number(request, "steps", 200_000, 0, inputs.MAX_STEPS)
    keep = inputs.flag(request, "keep_days_off", True)
    problem = inputs.read_problem(request)
    pinned = inputs.read_placed(request, "pinned", problem, keep)
    answer = _describe(problem)
    try:
        solution = solve(problem, seed, steps, keep, pinned)
    except Unsolvable as error:
        answer.update(placed=0, impossible=str(error), reasons=diagnose(problem, keep))
        return jsonify(answer)
    score = solution.score
    answer.update(
        placed=len(problem.lessons) - len(solution.missing),
        broken=solution.broken,
        reasons=diagnose(problem, keep) if solution.missing else [],
        score={key: getattr(score, key) for key in ("gaps", "edges", "over", "day_off", "points")},
        seconds=round(solution.seconds, 2),
        rows=[_row(problem, placed) for placed in solution.timetable],
        csv=guard(to_csv(problem, solution.timetable)),
    )
    return jsonify(answer)


def _describe(problem):
    """What the page needs to draw a week, with or without any lessons in it."""
    times = list(dict.fromkeys((slot.start, slot.end) for slot in problem.slots))
    times.sort(key=lambda time: parse_time(time[0]))  # the days may have different times
    return {
        "total": len(problem.lessons),
        "warnings": problem.warnings,
        "broken": [],
        "reasons": [],
        "impossible": "",
        "rows": [],
        "csv": "",
        "days": problem.days,
        "times": times,
        "sections": [{"id": s.id, "label": s.id} for s in problem.sections],
        "teachers": [{"id": t.id, "label": f"{t.name} ({t.id})"} for t in problem.teachers],
        "rooms": [{"id": r.id, "label": f"{r.id} ({r.kind.lower()})"} for r in problem.rooms],
    }


def _row(problem, placed):
    lesson, slot = placed.lesson, problem.slot_of[placed.slot]
    return {
        "section": lesson.section,
        "course": lesson.course,
        "name": problem.course_of[lesson.course].name,
        "kind": lesson.kind,
        "slot": slot.id,
        "day": slot.day,
        "start": slot.start,
        "end": slot.end,
        "room": placed.room,
        "teacher": placed.teacher,
        "teacherName": problem.teacher_of[placed.teacher].name,
    }


def _calendar():
    kinds = ("section", "teacher", "room")
    inputs.only(
        request, "sample", "timetable", "first_day", "weeks", *kinds, files=("files",)
    )  # fmt: skip
    chosen = [kind for kind in kinds if request.form.get(kind)]
    if len(chosen) != 1:
        raise LoadError(["choose exactly one section, teacher or room"])
    try:
        first_day = date.fromisoformat(request.form.get("first_day", ""))
    except ValueError:
        raise LoadError(["first_day must be a date like 2026-09-20"]) from None
    weeks = inputs.number(request, "weeks", None, 1, MAX_WEEKS)
    problem = inputs.read_problem(request)
    timetable = inputs.read_placed(request, "timetable", problem)
    if not timetable:
        raise LoadError(["timetable is missing"])
    timetable = lessons_of(problem, timetable, chosen[0], request.form[chosen[0]])
    text = to_ics(problem, timetable, first_day, weeks, datetime.now(UTC))
    return Response(
        text,
        mimetype="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="timetable.ics"'},
    )
