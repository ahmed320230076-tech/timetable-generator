"""Turning a request into a problem and options, or into a list of everything that is wrong.

Everything here stays in memory. A file name is only compared with the five expected ones.
"""

import io
from collections import Counter
from pathlib import Path

from flask import Request

from timetabler.check import check
from timetabler.model import FILES, load_files
from timetabler.records import LoadError
from timetabler.timetable_csv import parse_timetable
from timetabler.web.cells import plain

MAX_UPLOAD = 2 * 1024 * 1024
MAX_LESSONS = 3000
# The solvers' memory grows with these. The slots of one day are limited by the loader.
MAX_SLOTS, MAX_PEOPLE_OR_ROOMS = 120, 1000
MAX_CHOICES = 3_000_000  # lesson x time slot x qualified teacher
MAX_STEPS = 2_000_000


class InMemory(Request):
    """Werkzeug moves large uploads to a temporary file; this server writes nothing."""

    def _get_file_stream(self, *args, **kwargs):
        return io.BytesIO()


def only(request, *fields, files=()):
    """Refuse what the address does not know, so that a typing mistake is never ignored."""
    unknown = sorted({*request.form, *request.args} - set(fields))
    unknown += sorted(set(request.files) - set(files))
    if unknown:
        raise LoadError([f"unknown option: {name[:40]}" for name in unknown[:10]])


def sample_folder():
    """Installed, the sample is inside the package (see pyproject.toml); else in the repository."""
    installed = Path(__file__).parents[1] / "sample"
    return installed if installed.is_dir() else Path(__file__).parents[3] / "data" / "faculty"


def read_problem(request):
    uploads = [upload for upload in request.files.getlist("files") if upload.filename]
    sample = request.form.get("sample", "")
    if sample not in ("", "0", "1"):
        raise LoadError(["sample must be 1 or 0"])
    if sample == "1" and uploads:
        raise LoadError(["use either the sample or your own files, not both"])
    errors, texts = [], {}
    if sample == "1":
        for name in FILES:
            texts[name] = (sample_folder() / name).read_text(encoding="utf-8-sig")
    names = {name.lower(): name for name in FILES}
    strange = 0
    for upload in uploads:
        name = names.get(upload.filename.replace("\\", "/").rsplit("/", 1)[-1].lower())
        if name is None:
            strange += 1
        elif name in texts:
            errors.append(f"{name}: uploaded twice")
        else:
            try:
                text = upload.read().decode("utf-8-sig")
                texts[name] = text.replace("\r\n", "\n").replace("\r", "\n")
            except UnicodeDecodeError:
                errors.append(f"{name}: not a UTF-8 text file")
                texts[name] = None  # present, so it is not also reported as missing
    if strange:
        errors.append(f"{strange} of the files have other names than {', '.join(FILES)}")
    try:
        problem = load_files(texts)
    except LoadError as error:
        raise LoadError(errors + error.errors) from None
    if errors:
        raise LoadError(errors)
    _limit(problem)
    return problem


def _limit(problem):
    qualified = Counter(course for teacher in problem.teachers for course in teacher.courses)
    choices = len(problem.slots) * sum(qualified[lesson.course] for lesson in problem.lessons)
    checks = (
        (len(problem.lessons), MAX_LESSONS, "classes a week"),
        (len(problem.slots), MAX_SLOTS, "time slots"),
        (len(problem.teachers), MAX_PEOPLE_OR_ROOMS, "teachers"),
        (len(problem.rooms), MAX_PEOPLE_OR_ROOMS, "rooms"),
        (choices, MAX_CHOICES, "possible choices of time and teacher"),
    )
    errors = [
        f"too many {what}: {count:,}, the web page takes at most {most:,}"
        for count, most, what in checks
        if count > most
    ]
    if errors:
        raise LoadError(errors)


def number(request, field, default, lowest, highest):
    text = request.form.get(field, "").strip()
    if not text:
        if default is not None:
            return default
        raise LoadError([f"{field} is missing"])
    try:
        value = int(text) if len(text) <= 18 else None
    except ValueError:
        value = None
    if value is None or not lowest <= value <= highest:
        raise LoadError([f"{field} must be a whole number from {lowest:,} to {highest:,}"])
    return value


def flag(request, field, default):
    text = request.form.get(field, "")
    if text not in ("", "0", "1"):
        raise LoadError([f"{field} must be 1 or 0"])
    return default if not text else text == "1"


def read_placed(request, field, problem, keep_days_off=False):
    """The timetable CSV in `field` (absent: empty), refused if it breaks a rule."""
    text = request.form.get(field, "")
    if not text.strip():
        return []
    timetable = plain(parse_timetable(text, field))
    broken = check(problem, timetable, keep_days_off, complete=False)
    if broken:
        more = [f"... and {len(broken) - 50} more"] if len(broken) > 50 else []
        raise LoadError([f"{field}: {sentence}" for sentence in broken[:50]] + more)
    return timetable
