"""The README against the results, the data and the code.

Each function marked `claim` computes what it needs and returns the sentences of the README that
say it. A sentence is looked for as text, so a changed number or word fails. What no test can
confirm is listed in UNCHECKED with the reason, and no number may stand outside all of these.
"""

import ast
import inspect
import io
import json
import re
import shlex
import shutil
import statistics
import time
import tomllib
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields
from functools import cache

import pytest
import report
import run
import tradeoff
from builders import files, good, small_files
from outputs import FACULTY, RESULTS, ROOT, read_csv
from solvers import with_lecture_rooms
from tradeoff import middle_slots, people_limit, rooms_limit, short_groups

import timetabler.exact
import timetabler.solve
from original_solver import solve_original
from timetabler import cli
from timetabler.check import check
from timetabler.clock import parse_time
from timetabler.diagnose import diagnose, irreplaceable
from timetabler.improve import improve
from timetabler.model import COURSE_TYPES, FILES, MAX_SLOTS_A_DAY, load, load_files
from timetabler.records import KINDS, LoadError, Placed
from timetabler.rooms import assign_rooms
from timetabler.score import Weights
from timetabler.search import greedy, search
from timetabler.timetable_csv import write_timetable

README = (ROOT / "README.md").read_text(encoding="utf-8")
BLOCK = re.compile(r"<!-- table:[\w-]+ -->.*?<!-- /table -->", re.DOTALL)
CODE = re.compile(r"^```bash\n(.*?)^```", re.DOTALL | re.MULTILINE)
WORD = "zero one two three four five six seven eight nine ten eleven twelve".split()
NUMBER = re.compile(rf"\d+|\b(?:{'|'.join(WORD[1:])})\b", re.IGNORECASE)

# Sentences (or parts) that neither a result file nor this code can confirm.
UNCHECKED = {
    'My course project said "Success"': "the program as handed in is not part of this repository",
    "Nothing checked the result.": "the same: only a copy of its solver is here",
    "Placing every class was the easy part.": "a judgement",
    "The quick answer is close to the best one, and I can say how close.": (
        "'close' is a judgement; the two numbers behind it are checked"
    ),
    "which makes it unlikely to run in circles.": "a heuristic; no test can measure how unlikely",
    "The idea is Tomáš Müller's iterative forward search, which the timetabling system UniTime "
    "is built on.": "about other people's work",
    "for your phone": "no phone here; the calendar file itself is tested in test_ics.py",
    "Another one may be harder.": "about data that is not here",
    "The points per goal are my choice. Other values give other timetables.": (
        "who chose them cannot be tested"
    ),
    "This began as a course project.": "history",
}
# Values in the commands that are a free choice of the reader: only the parser accepts them.
UNCHECKED_VALUES = {
    "--time-limit 300": "how long to wait for the exact solver",
    "--first-day 2026-09-20": "an example date of a term",
    "--weeks 14": "an example length of a term",
}


def flat(text):
    return " ".join(text.split())


def rows(name, **wanted):
    return [r for r in read_csv(RESULTS, name) if all(r[k] == v for k, v in wanted.items())]


def median(found, column):
    return statistics.median(float(r[column]) for r in found)


def seconds(experiment, item):
    return median(rows("seconds", experiment=experiment, item=item), "seconds")


@cache
def faculty():
    return load(FACULTY)


@cache
def exact_rows():
    """{lecture rooms: the exact solver's row}, for the faculty without the extra person."""
    found = rows("tradeoff", method="exact", extra_like="")
    return {int(r["lecture_rooms"]): r for r in found}


def lecture_rooms():
    return sum(r.kind == "Lecture" for r in faculty().rooms)


def command(*arguments):
    """Run the real command line; return (exit code, everything it printed)."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = cli.main([str(a) for a in arguments])
    return code, out.getvalue()


def write_files(folder, texts):
    folder.mkdir(exist_ok=True)
    for name, text in texts.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def imports(module):
    tree = ast.parse((ROOT / "src" / "timetabler" / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
    return found


CLAIMS = {}


def claim(function):
    CLAIMS[function.__name__] = cache(function)
    return function


@claim
def what_it_does():
    assert imports("check") == {"collections", "timetabler.records"}
    assert "Exact solver:" in inspect.getsource(cli._print_proof)
    return [
        "Makes the weekly timetable of a university faculty and checks it with code that knows "
        "nothing about how it was made.",
        "With the exact solver it also says how far a timetable is from the best one possible.",
    ]


@claim
def the_picture_of_the_page():
    page = (ROOT / "src/timetabler/web/templates/index.html").read_text(encoding="utf-8")
    assert (ROOT / "docs" / "page.png").stat().st_size > 0
    assert 'id="verdict"' in page and 'id="week"' in page
    count = re.search(r'<dl id="numbers">.*?</dl>', page, re.DOTALL)[0].count("<dt>")
    return [
        f"![The web page: a verdict, {WORD[count]} numbers about comfort, and one section's "
        "week](docs/page.png)"
    ]


@claim
def the_sample():
    f = faculty()
    kinds = [r.kind for r in f.rooms]
    two_days = small_files()
    two_days["Instructor.csv"] += 'T9,Dee,"Not on Sunday, Monday",MATH\n'
    with pytest.raises(LoadError, match="unknown PreferredSlots"):
        load_files(two_days)
    assert any(t.day_off for t in f.teachers)
    return [
        f"The sample is one faculty: {len(f.lessons)} classes a week for {len(f.sections)} "
        f"sections, with {len(f.teachers)} teachers, {kinds.count('Lecture')} lecture rooms, "
        f"{kinds.count('Lab')} labs and {len(f.slots)} time slots.",
        "Each teacher may ask for one free day.",
    ]


@claim
def the_original():
    runs = rows("complete", solver="original")
    missing = [int(r["missing"]) for r in runs]
    wrong = {int(r["unqualified"]) for r in runs}
    assert len(wrong) == 1
    text = (FACULTY / "Instructor.csv").read_text(encoding="utf-8-sig")
    assert '"MTH111, ACM215' in text and " ACM215" not in faculty().course_of
    untrimmed = set()  # the courses somebody can teach, split the way the original did it
    for line in text.splitlines()[1:]:
        untrimmed |= set(line.split('"')[1].split(",") if '"' in line else [line.split(",")[-1]])
    assert " ACM215" in untrimmed
    orphans = sum(x.course not in untrimmed for x in faculty().lessons)
    # "main cause": with the spaces trimmed, hardly anything is missing
    trimmed = rows("complete", solver="original, names trimmed")
    assert median(trimmed, "missing") < 0.1 * median(runs, "missing")
    hundred = 100
    assert min(missing) > hundred
    return [
        f"while more than {hundred} classes were missing.",
        f"In {len(runs)} runs it left out {min(missing)} to {max(missing)} of the "
        f"{len(faculty().lessons)} classes, and gave {wrong.pop()} more to a person who was not "
        "qualified.",
        'The main cause was a space after a comma: with `"MTH111, ACM215"` it looked for a '
        f'course called `" ACM215"`, so {orphans} classes had no teacher.',
    ]


@claim
def a_checker():
    assert "check(problem, timetable" in inspect.getsource(timetabler.solve.judge)
    assert "return judge(" in inspect.getsource(timetabler.solve.solve)
    assert "judge(problem, proof.timetable" in inspect.getsource(cli._solve)
    return ["Now an independent checker reads every timetable that the program hands out."]


@claim
def placing_every_class():
    runs = rows("complete", solver="search", days_off="kept")
    whole = sum(r["missing"] == "0" for r in runs)
    assert whole == len(runs) and all(r["broken_rules"] == "0" for r in runs)
    fewest = min(
        n for n in range(1, lecture_rooms()) if not diagnose(with_lecture_rooms(faculty(), n))
    )
    assert all(
        r["missing"] == "0" for r in rows("rooms", solver="search", lecture_rooms=str(fewest))
    )
    assert diagnose(with_lecture_rooms(faculty(), fewest - 1))
    about = seconds("complete", "search, days off kept")
    return [
        f"A better search places all {len(faculty().lessons)} in about {about:.2f} seconds, in "
        f"{whole} of {len(runs)} runs, and keeps every free day.",
        f"It still can with {fewest} lecture rooms instead of {lecture_rooms()}. With "
        f"{fewest - 1} it is impossible, and the program says why.",
    ]


@claim
def the_quick_answer():
    most = max(int(r["steps"]) for r in rows("comfort", method="improve"))
    runs = rows("comfort", method="improve", steps=str(most))
    assert all(r[c] == "0" for r in runs for c in ("gaps", "over", "day_off", "missing"))
    left = median(runs, "edges")
    assert left == median(runs, "points")
    took = seconds("comfort", f"improve, {most} steps (without search)")
    usual = cli._parser().parse_args(["solve", "x"]).steps
    page = (ROOT / "src/timetabler/web/templates/index.html").read_text(encoding="utf-8")
    assert f'value="{most}"> Better' in page and f'value="{usual}" checked> Quick' in page
    half = seconds("comfort", "search")
    half += seconds("comfort", f"improve, {usual} steps (without search)")
    assert 0.3 < half < 0.7, "no longer 'about half a second'"
    usually = median(rows("comfort", method="improve", steps=str(usual)), "points")
    proof = rows("comfort", method="exact")[0]
    assert proof["proven"] == "True" and proof["bound"] == proof["points"] == proof["edges"]
    exact_times = [float(r["seconds"]) for r in rows("seconds") if r["item"].startswith("exact")]
    assert max(exact_times) < 5 * 60, "no longer 'a few minutes at most'"
    return [
        f'With {took:.0f} seconds of improving ("Better" on the web page, `--steps {most}` on '
        "the command line) no section has an empty slot between classes or an overfull day.",
        f"What is left are {left:g} classes in the first or last slot of a day (median of "
        f"{len(runs)} runs).",
        f"The default takes about half a second and leaves about {round(usually, -1):.0f}.",
        "An exact solver, which needs a few minutes at most, proves that "
        f"{proof['bound']} is the lowest number possible.",
    ]


@claim
def one_more_room():
    points = {n: int(r["points"]) for n, r in exact_rows().items()}
    now = lecture_rooms()
    assert points[now + 1] < points[now] and points[now + 2] == points[now + 1]
    return [f"**A {now + 1}th lecture room helps, a {now + 2}th does not.** See below."]


@claim
def people_who_cannot_be_spared():
    found = read_csv(RESULTS, "people")
    needed = [r for r in found if r["answer"] == "impossible"]
    others = [r for r in found if r["answer"] == "possible"]
    assert len(needed) + len(others) == len(found) == len(faculty().teachers)
    assert [r["name"] for r in needed] == [t.name for t in irreplaceable(faculty())]
    assert inspect.signature(irreplaceable).parameters["keep_days_off"].default is True
    return [
        f"**{len(needed)} of the {len(found)} teachers cannot be spared.** As long as everyone "
        "keeps their free day, there is no complete timetable without any one of them.",
        f"For each of the other {len(others)} the program found one.",
    ]


@claim
def what_a_room_saves():
    points = {n: int(r["points"]) for n, r in exact_rows().items()}
    now, first = lecture_rooms(), min(points)
    assert sorted(points) == list(range(first, max(points) + 1))
    saved = {points[n - 1] - points[n] for n in range(first + 1, now + 1)}
    assert len(saved) == 1
    # "early or late classes": the points equal a limit that counts such classes, and every
    # other goal would come on top of that. At the present rooms the parts are saved, too.
    for row in exact_rows().values():
        assert row["points"] == str(max(int(row["rooms_limit"]), int(row["people_limit"])))
    proof = rows("comfort", method="exact")[0]
    assert (proof["gaps"], proof["over"], proof["day_off"]) == ("0", "0", "0")
    assert int(proof["edges"]) == points[now]
    return [
        f"From {first} to {now} rooms, every extra lecture room saves {saved.pop()} early or "
        f"late classes a week, and the {now + 1}th saves {points[now] - points[now + 1]}."
    ]


@claim
def the_people_are_the_limit():
    now = lecture_rooms()
    after = {int(r["points"]) for n, r in exact_rows().items() if n > now}
    assert len(after) == 1
    rest = after.pop()
    # For any number of rooms: the people limit does not look at rooms, so it stays a lower
    # bound, and a timetable for now + 1 rooms stays valid when rooms are added.
    huge = with_lecture_rooms(faculty(), 1000)
    assert people_limit(huge)[0] == rest and rooms_limit(huge) == 0
    one_extra = search(with_lecture_rooms(faculty(), now + 1), 0)
    assert not check(huge, one_extra.timetable, keep_days_off=True)
    groups = short_groups(with_lecture_rooms(faculty(), now + 1))
    assert all(over > 0 for over, *_ in groups) and sum(g[0] for g in groups) == rest
    assert all(len(people) <= 4 for _, _, _, people, _ in groups), "no longer 'few'"
    assert middle_slots(faculty())
    # the experiment behind these numbers never gives up a free day
    for solver in (search, improve, timetabler.exact.exact):
        assert inspect.signature(solver).parameters["keep_days_off"].default is True
    assert "keep_days_off" not in inspect.getsource(tradeoff)
    return [
        f"After that nothing changes: {rest} remain, however many rooms there are.",
        f"Now the people are the limit: in {WORD[len(groups)]} groups of courses, the few "
        "teachers who are qualified do not have enough free slots in the middle of the day.",
        "All of this is with every free day kept.",
    ]


@claim
def both_limits():
    cases = exact_rows()
    began = time.perf_counter()
    rooms_limit(faculty())
    people_limit(faculty())
    assert time.perf_counter() - began < 1
    for n, row in cases.items():
        problem = with_lecture_rooms(faculty(), n)
        higher = max(rooms_limit(problem), people_limit(problem)[0])
        assert row["proven"] == "True" and int(row["points"]) == higher, n
    return [
        "Both limits, full lecture rooms and too few qualified people, can be calculated in a "
        "moment, without the solver.",
        f"In all {len(cases)} cases the best timetable of the exact solver has exactly as many "
        "points as the higher of the two.",
    ]


@claim
def the_points():
    w = Weights()
    return [
        "A class costs points when it makes the week uncomfortable. Fewer points are better.",
        f"| An empty slot between two classes of a section | {w.gap} |",
        f"| A class in the first or last slot of a day | {w.edge} |",
        f"| A class more on one day than an even spread over the week needs | {w.over} |",
        f"| A class on the teacher's free day (only if free days may be broken) | {w.day_off} |",
    ]


@claim
def the_tables():
    runs = {
        len(rows("complete", solver=s, days_off=d))
        for s, d in {(r["solver"], r["days_off"]) for r in rows("complete")}
    }
    assert len(runs) == 1 and len(faculty().rooms) == len(set(faculty().room_of))
    assert all(r["day_off"] == "0" for r in rows("comfort"))
    # greedy never takes a lesson out again; search does
    assert "board.remove" not in inspect.getsource(greedy)
    assert "board.remove" in inspect.getsource(search)
    assert ".remove(" not in inspect.getsource(solve_original)
    versions = list(dict.fromkeys(r["version"] for r in rows("week")))
    assert len({r["section"] for r in rows("week")}) == 1
    summary = (RESULTS / "summary.md").read_text(encoding="utf-8")
    assert "## Fewer lecture rooms" in summary and "## One person absent" in summary
    assert [r["teacher"] for r in read_csv(RESULTS, "people")] == [t.id for t in faculty().teachers]
    assert "improve(problem, found.timetable" in inspect.getsource(timetabler.solve.solve)
    assert rows("comfort", method="exact")[0]["proven"] == "True"
    return [
        f"**Is every class placed?** {lecture_rooms()} lecture rooms, {runs.pop()} runs each, "
        "median and range:",
        '**Original** is my course project as handed in; with "names trimmed" only the spaces '
        "are repaired.",
        "**Greedy** places the hardest classes first and never takes one out again.",
        "**Search** may take classes out to make room for others.",
        "**Improve** starts from search and makes the week more comfortable.",
        "**Exact** is the solver that proves the best.",
        f"**How comfortable is the week?** {lecture_rooms()} lecture rooms, free days kept:",
        f"![One section's week in {WORD[len(versions)]} timetables](results/figures/week.png)",
        "All tables are in [results/summary.md](results/summary.md), and the answer for each "
        "teacher is in [results/people.csv](results/people.csv).",
    ]


@claim
def try_it():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    python = project["requires-python"].removeprefix(">=")
    port = cli._parser().parse_args(["serve"]).port
    assert '"127.0.0.1", args.port' in inspect.getsource(cli._serve)
    page = (ROOT / "src/timetabler/web/templates/index.html").read_text(encoding="utf-8")
    for wanted in ('"section"', '"teacher"', '"room"', 'id="sample"', 'id="again"', 'id="csv"'):
        assert wanted in page
    assert 'id="calendar"' in page
    return [
        f"Needs Python {python} or newer.",
        f"Then open http://127.0.0.1:{port}.",
        f"You can use the sample or your own {WORD[len(FILES)]} files, look at any section, "
        "teacher or room, pin the classes you like and make the rest again.",
        "The result can be saved as a CSV file or as a calendar",
        "The same from the command line:",
    ]


def file_rows():
    """{file name: what its row in the README says}, put together from what the loader takes."""
    quoted = ", ".join(f"`{name}`" for name in ("MTH111", "ACM215"))
    types = [f"`{name}`" for name in COURSE_TYPES]
    lecture, lab = (f"`{kind}`" for kind in KINDS)
    both = WORD[len(COURSE_TYPES["Lecture and Lab"])]
    return {
        "TimeSlots.csv": "`TimeSlotID`, `Day`, `StartTime`, `EndTime` (like `9:00 AM` or "
        f"`13:30`; at most {MAX_SLOTS_A_DAY} slots a day, and they must not overlap)",
        "Courses.csv": "`CourseID`, `CourseName`, `Credits`, `Type` "
        f"({types[0]}, {types[1]} or {types[2]}, which means {both} classes a week)",
        "Instructor.csv": "`InstructorID`, `Name`, `PreferredSlots` (`Any time` or, for "
        "example, `Not on Monday`), `QualifiedCourses` (course ids in one quoted list: "
        f'`"{quoted.replace("`", "")}"`)',
        "Rooms.csv": f"`RoomID`, `Type` ({lecture} or {lab}), `Capacity`",
        "Sections.csv": "`SectionID`, `StudentCount`, `Courses` (a quoted list as above)",
    }


@claim
def checking_and_loading():
    assert all((FACULTY / name).is_file() for name in FILES)
    said = file_rows()
    assert list(said) == list(FILES)
    for name, columns in FILES.items():
        assert set(columns) <= set(re.findall(r"`(\w+)`", said[name])), name
    assert parse_time("9:00 AM") < parse_time("13:30")
    assert '"MTH111, ACM215' in (FACULTY / "Instructor.csv").read_text(encoding="utf-8-sig")
    overlapping = small_files()
    overlapping["TimeSlots.csv"] += "Sunday,9:30,10:30,TS9\n"
    with pytest.raises(LoadError, match="overlap"):
        load_files(overlapping)
    assert any(t.day_off == "Monday" for t in faculty().teachers)
    return [
        "`check` works for any timetable in that CSV format, also one made by hand.",
        "`solve` checks its own result and ends with exit code 1 if anything is missing or broken.",
        f"Your own faculty needs {WORD[len(FILES)]} CSV files like those in "
        "[data/faculty](data/faculty).",
        "Mistakes in them are listed together, with the file and, where there is one, the line.",
        *(f"| `{name}` | {cell} |" for name, cell in said.items()),
    ]


@claim
def search_and_improve():
    assert "removed[x] += 1" in inspect.getsource(search)
    f = faculty()
    found = search(f, 0)
    better = improve(f, found.timetable, 0, 2000)
    assert not check(f, better.timetable, keep_days_off=True)
    return [
        "**Search** takes a class that has no place yet, puts it where it disturbs least, and "
        "takes out whatever is in the way.",
        "Classes that were taken out often become harder to take out again,",
        "**Improve** is simulated annealing: a class moves to another slot, or two classes swap, "
        "and a worse week is accepted less and less often. No rule is ever broken on the way.",
    ]


@claim
def rooms_and_exact():
    problem = load_files(
        files(
            courses=[("MATH", "Lecture")],
            teachers=[("T1", "Ada", ("MATH",), None), ("T2", "Bob", ("MATH",), None)],
            rooms=[("BIG", "Lecture", 90), ("MID", "Lecture", 60), ("LOW", "Lecture", 30)],
            sections=[("A", 20, ("MATH",)), ("B", 50, ("MATH",))],
        )
    )
    asked = [Placed(x, "TS0", "", f"T{n + 1}") for n, x in enumerate(problem.lessons)]
    given = {p.lesson.section: p.room for p in assign_rooms(problem, asked)}
    assert given == {"B": "MID", "A": "LOW"}
    a, b = problem.lessons
    in_a_row = [Placed(b, "TS0", "", "T2"), Placed(a, "TS1", "", "T2")]
    assert [p.room for p in assign_rooms(problem, in_a_row)] == ["MID", "MID"]
    assert "exact(problem, solution.timetable" in inspect.getsource(cli._solve)
    assert "cp_model.INFEASIBLE" in inspect.getsource(timetabler.exact.exact)
    return [
        "**Rooms** need no search. In each slot the biggest section gets the smallest room that "
        "fits. A teacher with two classes in a row stays in the same room if the others still "
        "fit.",
        "**Exact** describes the problem to OR-Tools CP-SAT with the same points, and starts from "
        "the improved timetable. It finds the best timetable and proves it, or gives a lower "
        "limit, or proves that there is no complete timetable.",
    ]


@claim
def check_and_diagnose():
    steps = re.findall(r"^\d\. \*\*(\w+)\*\*", README, re.MULTILINE)
    before = [s.lower() for s in steps[: steps.index("Check")]]
    assert before == ["search", "improve", "rooms", "exact"]
    assert not imports("check") & {f"timetabler.{module}" for module in before}
    nine = with_lecture_rooms(faculty(), 9)
    said = diagnose(nine)
    assert len(said) == 1 and said[0] == rows("rooms", lecture_rooms="9")[0]["diagnose"]
    source = inspect.getsource(diagnose)
    assert all(x in source for x in ("_crowded_sections", "_too_few_rooms", "_too_few_teacher"))
    return [
        "**Check** goes through the rules one by one. It shares no code with the "
        f"{WORD[len(before)]} steps above.",
        "**Diagnose** looks for a proof that no timetable can exist: too many classes for a "
        "section, too few rooms of a size, or too few teacher hours for a group of courses "
        "(maximum flow).",
        f"For example, with {sum(r.kind == 'Lecture' for r in nine.rooms)} lecture rooms: "
        f'"{said[0]}".',
    ]


@claim
def the_tests():
    # Every sentence the checker can say is expected by a planted mistake.
    planted = (ROOT / "tests" / "test_check.py").read_text(encoding="utf-8")
    source = (ROOT / "src/timetabler/check.py").read_text(encoding="utf-8")
    said = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.JoinedStr)]
    assert len(said) > 10
    for node in said:
        parts = [re.escape(v.value) if isinstance(v, ast.Constant) else ".+" for v in node.values]
        if parts != [".+", re.escape(": "), ".+"]:  # the frame around the others
            assert re.search("".join(parts), planted), ast.unparse(node)
    exact_tests = (ROOT / "tests" / "test_exact.py").read_text(encoding="utf-8")
    assert "def test_exact_equals_brute_force" in exact_tests
    assert "all_timetables(problem" in exact_tests
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    node = re.search(r"node-version: (\d+)", ci)[1]
    assert all(x in (ROOT / "tests/page.test.mjs").read_text(encoding="utf-8")
               for x in ("Chrome", "Chromium", "Edge"))  # fmt: skip
    return [
        "Every kind of mistake is planted into a good timetable, and the checker must find it.",
        "On small random faculties the exact solver must agree with trying every possibility.",
        "The saved results are computed again where that is quick, and the numbers in this README "
        "are compared with them.",
        f"The last command plays the web page in a real browser (Node {node} and Chrome, "
        "Chromium or Edge).",
    ]


@claim
def making_the_results_again():
    assert all((RESULTS / f"{name}.csv").is_file() for name in run.FULL)
    taken = rows("seconds")
    total = sum(float(r["seconds"]) for r in taken)
    exact = sum(float(r["seconds"]) for r in taken if r["item"].startswith("exact"))
    assert exact > total / 2
    setup = json.loads((RESULTS / "setup.json").read_text(encoding="utf-8"))
    assert set(setup["options"]) == set(run.FULL)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    assert any(x.startswith("matplotlib") for x in extras["plots"]) and "plots]" in extras["dev"][0]
    return [
        "`python experiments/run.py` makes all results again.",
        f"It takes about {5 * round(total / 60 / 5)} minutes, mostly for the exact solver.",
        "`experiments/report.py` and `experiments/plots.py` turn them into tables and figures; "
        "the plots need the extra `dev` or `plots`.",
    ]


@claim
def limitations():
    f = faculty()
    faculties = sum(folder.is_dir() for folder in (ROOT / "data").iterdir())
    assert len(set(f.lessons)) == len(f.lessons)  # one class a week of each
    assert [x.name for x in fields(Placed)] == ["lesson", "slot", "room", "teacher"]
    changes = [median(rows("comfort", method="search"), "room_changes")]
    most = max(int(r["steps"]) for r in rows("comfort", method="improve"))
    changes.append(median(rows("comfort", method="improve", steps=str(most)), "room_changes"))
    assert changes[1] > changes[0] and "room_changes" not in inspect.getsource(improve)
    counts = {int(r["lecture_rooms"]) for r in rows("rooms")}
    nine = min(counts)
    assert diagnose(with_lecture_rooms(f, nine))
    left = {s: median(rows("rooms", solver=s, lecture_rooms=str(nine)), "missing")
            for s in ("search", "greedy")}  # fmt: skip
    assert left["search"] > left["greedy"]
    return [
        f"All results come from {WORD[faculties]} faculty.",
        "Every class takes one slot a week. Labs that take two slots in a row are not possible, "
        "and students are only seen as whole sections.",
        "Teachers who have two classes in a row keep their room when that is possible, but "
        "improving the week does not look at this: the number of room changes went up from "
        f"{changes[0]:g} to {changes[1]:g}.",
        "When there is no complete timetable, search can leave out more classes than greedy: "
        f"{left['search']:g} against {left['greedy']:g} with {nine} lecture rooms.",
    ]


@claim
def where_things_are():
    for folder in ("src/timetabler", "experiments", "results", "data/faculty", "results/figures"):
        assert (ROOT / folder).is_dir()
    assert all(re.fullmatch(r"Teacher \d\d", t.name) for t in faculty().teachers)
    assert (ROOT / "experiments" / "original_solver.py").is_file()
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    general = {f"LRA40{n}": f"Foreign Language ({n})" for n in range(1, 5)}
    general |= {"LRA101": "Culture and Society", "LRA107": "Selected topics in arts"}
    general |= {"LRA108": "Ancient Art and Architecture", "LRA110": "Modern History"}
    general |= {"LRA205": "Business Regulations"}
    assert {i: faculty().course_of[i].name for i in general} == general
    return [
        "| `src/timetabler` | The package: loader, checker, solvers, command line, web page |",
        "| `experiments` | The scripts behind the results, and the original solver with its "
        "mistakes |",
        "| `results` | CSV files, tables and figures |",
        "| `data/faculty` | The sample. Staff names are replaced by numbers, and a few course "
        "titles by more general ones |",
        "The original solver is kept in [experiments/original_solver.py]"
        "(experiments/original_solver.py) for comparison.",
        "[MIT](LICENSE)",
    ]


@pytest.mark.parametrize("name", CLAIMS)
def test_the_readme_says_what_is_true(name):
    text = flat(README)
    for sentence in CLAIMS[name]():
        assert sentence in text, sentence


def test_the_web_page_has_no_login_and_answers_only_to_this_computer():
    pytest.importorskip("flask")
    from timetabler.web.app import create_app

    assert (
        "The web page is made for one person on their own computer. It has no login, and it only "
        "answers to that computer." in flat(README)
    )
    client = create_app().test_client()
    assert client.get("/", base_url="http://127.0.0.1").status_code == 200
    assert client.get("/", base_url="http://example.org").status_code == 400


def test_the_web_page_says_what_the_readme_says_about_the_files():
    page = (ROOT / "src/timetabler/web/templates/index.html").read_text(encoding="utf-8")
    listed = re.findall(r"<dt>([\w.]+)</dt>\s*<dd>(.*?)</dd>", page, re.DOTALL)
    as_html = {n: re.sub(r"`([^`]*)`", r"<code>\1</code>", cell) for n, cell in file_rows().items()}
    assert {name: flat(cell) for name, cell in listed} == as_html


def test_the_table_blocks_are_the_tables_of_the_results():
    assert report.fill_readme(README, report.readme_tables(RESULTS)) == README
    assert re.findall(r"<!-- table:(\w+) -->\n\|", README) == ["complete", "comfort"]


def linked_file(target):
    """What a link of the README leads to. The badge leads to a page on GitHub, made from a file."""
    name = target.removeprefix("../../actions/workflows/").removesuffix("/badge.svg")
    return ROOT / (target if name == target else f".github/workflows/{name}")


def test_every_link_leads_somewhere():
    targets = re.findall(r"\]\(([^)]+)\)", README)
    assert len(targets) >= 6
    for target in targets:
        assert linked_file(target).exists(), target


def commands():
    return [line for block in CODE.findall(README) for line in block.splitlines()]


def test_every_command_is_accepted():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    seen = []
    for line in commands():
        words = shlex.split(line)
        seen.append(words[0])
        if words[0] == "timetabler":
            args = cli._parser().parse_args(words[1:])
            if hasattr(args, "folder"):
                assert (ROOT / args.folder).is_dir(), line
        elif words[:3] == ["pip", "install", "-e"]:
            extras = re.fullmatch(r"\.\[([\w,]+)\]", words[3])[1].split(",")
            assert set(extras) <= set(project["optional-dependencies"]), line
            assert len(words) == 4
        elif words[0] == "node":
            assert words[1] == "--test" and (ROOT / words[2]).is_file(), line
        else:
            assert words == ["pytest"], line
    assert seen == ["pip"] + ["timetabler"] * 6 + ["pip", "pytest", "node"]
    for value in UNCHECKED_VALUES:
        assert any(value in line for line in commands()), value


def test_the_quick_commands_do_their_work(tmp_path, monkeypatch):
    """Run in a scratch folder; `serve` and `--exact` are only parsed (they take long)."""
    shutil.copytree(FACULTY, tmp_path / "data" / "faculty")
    monkeypatch.chdir(tmp_path)
    ran = []
    for line in commands():
        words = shlex.split(line)
        if words[0] != "timetabler" or words[1] == "serve" or "--exact" in words:
            continue
        code, out = command(*words[1:])
        ran.append(words[1])
        assert code == 0, out
    assert ran == ["solve", "check", "diagnose", "calendar"]
    assert b"BEGIN:VEVENT" in (tmp_path / "my.ics").read_bytes()


def test_check_takes_a_timetable_made_by_hand(tmp_path):
    folder = write_files(tmp_path / "f", small_files())
    write_timetable(tmp_path / "hand.csv", load_files(small_files()), good())
    code, out = command("check", folder, tmp_path / "hand.csv")
    assert (code, "Valid: 4 lessons" in out) == (0, True), out


def test_solve_ends_with_1_when_something_is_missing_or_broken(tmp_path, monkeypatch):
    texts = files(
        slots=(1,),
        courses=[("MATH", "Lecture"), ("ART", "Lecture")],
        teachers=[("T1", "Ada", ("MATH", "ART"), None)],
        rooms=[("L1", "Lecture", 80)],
        sections=[("A", 5, ("MATH", "ART"))],
    )
    code, out = command("solve", write_files(tmp_path / "short", texts))
    assert code == 1 and "missing from the timetable" in out
    folder = write_files(tmp_path / "fine", small_files())
    assert command("solve", folder, "--steps", "10")[0] == 0
    monkeypatch.setattr(timetabler.solve, "check", lambda *a, **k: ["planted"])
    code, out = command("solve", folder, "--steps", "10")
    assert code == 1 and "planted" in out


def test_all_mistakes_are_listed_at_once(tmp_path):
    texts = small_files()
    for n in range(12):
        texts["Rooms.csv"] += f"X{n},Garage,3\n"
    texts["Courses.csv"] += "ART,Art,two,Lecture\n"
    code, out = command("check", write_files(tmp_path / "f", texts), "none.csv")
    assert code == 2 and len(out.splitlines()) == 13
    assert all(re.match(r"error: \w+\.csv, line \d+: ", x) for x in out.splitlines()), out


def test_exact_proves_or_gives_a_lower_limit(tmp_path):
    pytest.importorskip("ortools")
    folder = write_files(tmp_path / "f", small_files())
    code, out = command("solve", folder, "--exact", "--time-limit", "20")
    assert code == 0 and "is proven to be the best possible" in out, out


def test_no_number_stands_unchecked():
    prose = flat(CODE.sub(" ", BLOCK.sub(" ", README)))
    sentences = [s for check_it in CLAIMS.values() for s in check_it()]
    # said by the test of the web page above
    sentences.append("The web page is made for one person on their own computer.")
    for part in UNCHECKED:
        assert part in flat(README), f"listed as unchecked but not in the README: {part}"
    prose = re.sub(r"(?m)\b[1-9]\. (?=\*\*)", " ", prose)  # the numbers of the two lists
    for sentence in sorted([*sentences, *UNCHECKED], key=len, reverse=True):
        prose = prose.replace(sentence, " ")
    left = [prose[max(0, m.start() - 40) : m.end() + 40] for m in NUMBER.finditer(prose)]
    assert not left, left


def test_the_commands_hold_no_other_numbers():
    text = "\n".join(commands())
    for value in [*UNCHECKED_VALUES, "S1_L1"]:  # S1_L1 is tried by running the command
        text = text.replace(value, "")
    assert not NUMBER.findall(text), text
