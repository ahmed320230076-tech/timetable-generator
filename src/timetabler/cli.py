"""The command line. Exit code 0: fine; 1: no valid timetable; 2: the input could not be used."""

import argparse
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

from timetabler.check import check
from timetabler.diagnose import diagnose, irreplaceable
from timetabler.exact import exact
from timetabler.ics import CalendarError, lessons_of, to_ics
from timetabler.model import load
from timetabler.records import LoadError, Unsolvable
from timetabler.score import score
from timetabler.solve import judge, solve
from timetabler.timetable_csv import read_timetable, write_timetable
from timetabler.web.cells import plain

SHOWN = 10  # sentences of one kind before "and N more"
WARNINGS = 3  # the same for warnings about the data; diagnose lists them all


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a name the console cannot show is not fatal
    args = _parser().parse_args(argv)
    try:
        if args.run is _serve:
            return _serve(args)
        problem = load(args.folder)
        shown = None if args.run is _diagnose else WARNINGS
        _list(problem.warnings, "warning: ", sys.stderr, shown, " (diagnose lists them all)")
        return args.run(problem, args)
    except LoadError as error:
        for line in error.errors:
            print(f"error: {line}", file=sys.stderr)
    except OSError as error:
        print(f"error: {error.filename}: {error.strerror}", file=sys.stderr)
    except CalendarError as error:
        print(f"error: {error}", file=sys.stderr)
    except ImportError as error:
        print(f"error: {error}", file=sys.stderr)
    return 2


def _solve(problem, args):
    keep = not args.ignore_days_off
    try:
        solution = solve(problem, args.seed, args.steps, keep)
        proof = None
        if args.exact:
            began = time.perf_counter()
            proof = exact(problem, solution.timetable, keep, time_limit=args.time_limit)
            if proof.timetable:
                seconds = solution.seconds + time.perf_counter() - began
                solution = judge(problem, proof.timetable, keep, seconds)
    except Unsolvable as error:
        print(f"No timetable exists: {error}")
        _list(diagnose(problem, keep), "  ")
        return 1

    total = len(problem.lessons)
    placed = total - len(solution.missing)
    print(f"Placed {placed} of {total} lessons in {solution.seconds:.1f} s.")
    _print_score(solution.score)
    if proof is not None:
        _print_proof(proof)
    if args.output:
        write_timetable(args.output, problem, solution.timetable)
        print(f"Written to {args.output}")
    if solution.ok:
        print("Checked: every lesson placed, no rule broken.")
        return 0
    print(f"NOT a valid timetable, {len(solution.broken)} broken rules:")
    _list(solution.broken, "  ")
    _print_reasons(diagnose(problem, keep))
    return 1


def _check(problem, args):
    timetable = plain(read_timetable(args.timetable))
    broken = check(problem, timetable, keep_days_off=not args.ignore_days_off)
    if broken:
        print(f"{len(broken)} broken rules:")
        _list(broken, "  ")
        return 1
    print(f"Valid: {len(timetable)} lessons, no rule broken.")
    _print_score(score(problem, timetable))
    return 0


def _diagnose(problem, args):
    keep = not args.ignore_days_off
    reasons = diagnose(problem, keep)
    _print_reasons(reasons)
    people = [teacher.name for teacher in irreplaceable(problem, keep)]
    if people:
        print(f"No timetable without any one of these people: {', '.join(people)}.")
    return 1 if reasons else 0


def _calendar(problem, args):
    timetable = plain(read_timetable(args.timetable))
    broken = check(problem, timetable, complete=False)
    if broken:
        print(f"No calendar written, {len(broken)} broken rules:")
        _list(broken, "  ")
        return 1
    what = next(kind for kind in ("section", "teacher", "room") if getattr(args, kind))
    chosen = lessons_of(problem, timetable, what, getattr(args, what))
    text = to_ics(problem, chosen, args.first_day, args.weeks, datetime.now(UTC))
    Path(args.output).write_bytes(text.encode())  # bytes: the CRLF line ends must stay
    print(f"{len(chosen)} weekly events written to {args.output}")
    return 0


def _serve(args):
    try:
        from werkzeug.serving import make_server

        from timetabler.web.app import create_app
    except ImportError as error:
        raise ImportError(
            f"the web page needs Flask ({error}); pip install timetable-generator[web]"
        ) from None
    server = make_server("127.0.0.1", args.port, create_app(), threaded=True)
    print(f"Serving on http://127.0.0.1:{server.server_port}/ (Ctrl+C stops)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _print_score(result):
    print(
        f"Points {result.points} (fewer is better): {result.gaps} gap slots, {result.edges} "
        f"lessons first or last in the day, {result.over} above the even daily share, "
        f"{result.day_off} on a teacher's free day. Room changes: {result.room_changes}."
    )


def _print_proof(proof):
    if proof.impossible:
        print("Exact solver: proven that no complete timetable exists.")
    elif proof.optimal:
        print(f"Exact solver: {proof.points} points is proven to be the best possible.")
    else:
        print(f"Exact solver: not finished; no timetable can have fewer than {proof.bound} points.")


def _print_reasons(reasons):
    if reasons:
        print("No timetable can exist:")
        _list(reasons, "  ")
    else:
        print("Found no proof that a timetable is impossible (the counts do not prove one exists).")


def _list(sentences, prefix, stream=None, shown=SHOWN, hint=""):
    for sentence in sentences[:shown]:
        print(f"{prefix}{sentence}", file=stream)
    if shown is not None and len(sentences) > shown:
        print(f"{prefix}... and {len(sentences) - shown} more{hint}", file=stream)


def _at_least(kind, lowest):
    def read(text):
        value = kind(text)
        if not value >= lowest:
            raise argparse.ArgumentTypeError(f"must be at least {lowest}")
        return value

    read.__name__ = kind.__name__
    return read


def _date(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date like 2026-09-20: '{text}'") from None


def _parser():
    parser = argparse.ArgumentParser(prog="timetabler", description="University timetables.")
    commands = parser.add_subparsers(required=True, metavar="command")
    helps = {
        "solve": (_solve, "make a timetable and check it"),
        "check": (_check, "check a timetable file against the rules"),
        "diagnose": (_diagnose, "say why no timetable can exist"),
    }
    sub = {}
    for name, (run, text) in helps.items():
        sub[name] = commands.add_parser(name, help=text, description=text)
        sub[name].set_defaults(run=run)
        sub[name].add_argument("folder", help="folder with the five CSV files")
    sub["check"].add_argument("timetable", help="timetable CSV file")
    for name in helps:
        sub[name].add_argument(
            "--ignore-days-off", action="store_true", help="free days are wishes, not rules"
        )
    solving = sub["solve"]
    solving.add_argument("--seed", type=int, default=0)
    solving.add_argument(
        "--steps", type=_at_least(int, 0), default=200_000, help="improvement steps"
    )
    solving.add_argument("--exact", action="store_true", help="then run the exact solver")
    solving.add_argument(
        "--time-limit", type=_at_least(float, 1), default=120.0, help="seconds for --exact"
    )
    solving.add_argument("-o", "--output", help="write the timetable to this CSV file")

    text = "write one section's, teacher's or room's week as a calendar (.ics)"
    calendar = commands.add_parser("calendar", help=text, description=text)
    calendar.set_defaults(run=_calendar)
    calendar.add_argument("folder", help="folder with the five CSV files")
    calendar.add_argument("timetable", help="timetable CSV file")
    whose = calendar.add_mutually_exclusive_group(required=True)
    for kind in ("section", "teacher", "room"):
        whose.add_argument(f"--{kind}", metavar="ID")
    calendar.add_argument("--first-day", type=_date, required=True, help="of term, like 2026-09-20")
    calendar.add_argument("--weeks", type=int, required=True)
    calendar.add_argument("-o", "--output", required=True, help="the .ics file to write")

    text = "open the web page on this computer"
    serving = commands.add_parser("serve", help=text, description=text)
    serving.set_defaults(run=_serve)
    serving.add_argument("--port", type=_at_least(int, 0), default=8000)
    return parser
