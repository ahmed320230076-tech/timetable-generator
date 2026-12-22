"""The experiments: they run, the saved numbers are true, and tables follow the CSV files."""

import shutil
from dataclasses import replace

import plots
import pytest
import report
import run
from builders import files
from comfort import median_section, week
from outputs import RESULTS, Clock, read_csv
from people import decide, people
from solvers import complete, rooms, with_lecture_rooms
from tradeoff import group_text, one_more, people_limit, rooms_limit, scarcest

from timetabler.diagnose import diagnose
from timetabler.exact import exact
from timetabler.improve import improve
from timetabler.model import load_files
from timetabler.score import score
from timetabler.search import search

NAMES = ("complete", "rooms", "comfort", "tradeoff", "people", "week")


@pytest.fixture(scope="module")
def quick(tmp_path_factory):
    pytest.importorskip("ortools")
    out = tmp_path_factory.mktemp("quick")
    assert run.main(["--quick", "--out", str(out)]) == 0
    return out


def test_every_experiment_runs(quick):
    for name in NAMES:
        assert read_csv(quick, name)
    timed = {r["experiment"] for r in read_csv(quick, "seconds")}
    assert timed == set(run.FULL)
    assert (quick / "setup.json").is_file()
    for name in run.FULL:
        assert b"\r" not in (quick / f"{name}.csv").read_bytes()


def test_the_options_reach_the_experiments(quick):
    assert {r["seed"] for r in read_csv(quick, "complete")} == {"0", "1"}
    assert {r["lecture_rooms"] for r in read_csv(quick, "rooms")} == {"14", "10"}
    comfort = read_csv(quick, "comfort")
    assert {r["steps"] for r in comfort} == {"", "1000", "3000"}
    # different seeds give different timetables
    assert len({r["gaps"] + "," + r["edges"] for r in comfort if r["method"] == "search"}) == 2
    tradeoff = read_csv(quick, "tradeoff")
    assert {r["lecture_rooms"] for r in tradeoff} == {"14", "20"}
    assert any(r["extra_like"] for r in tradeoff)  # the what-if ran


def test_one_experiment_keeps_the_times_of_the_others(quick, tmp_path):
    shutil.copytree(quick, tmp_path / "copy")
    assert run.main(["--quick", "--only", "complete", "--out", str(tmp_path / "copy")]) == 0
    timed = {r["experiment"] for r in read_csv(tmp_path / "copy", "seconds")}
    assert timed == set(run.FULL)


def test_quick_never_replaces_the_real_results():
    with pytest.raises(SystemExit):
        run.main(["--quick"])


def small_case(day_off=None, rooms=(("L1", "Lecture", 80), ("L2", "Lecture", 80))):
    """Two days of 3 slots, so one middle slot a day. Five sections take one lecture each."""
    return load_files(
        files(
            courses=[("MATH", "Lecture")],
            teachers=[("T1", "Ada", ("MATH",), day_off)],
            rooms=list(rooms),
            sections=[(f"S{n}", 50, ("MATH",)) for n in range(5)],
        )
    )


def test_the_limits_on_a_case_done_by_hand():
    problem = small_case()
    assert rooms_limit(problem) == 1  # 5 lectures, 2 middle slots x 2 rooms
    assert people_limit(problem)[0] == 3  # Ada has 2 middle slots for 5 lectures
    assert people_limit(small_case("Monday"))[0] == 4  # and 1 without Monday
    assert group_text(problem) == "5 classes of MATH for Ada (2 free middle slots)"
    # a room that is too small for them does not count
    small_room = (("L1", "Lecture", 80), ("L2", "Lecture", 20))
    assert rooms_limit(small_case(rooms=small_room)) == 3
    assert rooms_limit(with_lecture_rooms(problem, 3)) == 0


def test_more_rooms_and_one_more_person():
    problem = small_case("Monday")
    more = with_lecture_rooms(problem, 5)
    assert len({r.id for r in more.rooms}) == len(more.rooms) == 5
    assert [r.id for r in with_lecture_rooms(problem, 1).rooms] == ["L1"]
    twin = one_more(problem, scarcest(problem)).teachers[-1]
    assert (twin.courses, twin.day_off, twin.id) == (("MATH",), "Monday", "T02")
    assert people_limit(one_more(problem, scarcest(problem)))[0] == 3


def test_a_timetable_never_has_fewer_points_than_the_limits():
    pytest.importorskip("ortools")
    problem = small_case()
    many = replace(problem, teachers=one_more(problem, problem.teachers[0]).teachers)
    result = exact(many, time_limit=10)
    assert result.optimal
    assert result.points >= max(rooms_limit(many), people_limit(many)[0])


def test_the_saved_limits_are_never_above_the_points():
    rows = read_csv(RESULTS, "tradeoff")
    for row in rows:
        limit = max(int(row["rooms_limit"]), int(row["people_limit"]))
        for column in ("points", "bound") if row["proven"] == "True" else ("points",):
            if row[column]:
                assert int(row[column]) >= limit, row
    exact_rows = {(r["lecture_rooms"], r["extra_like"]): r for r in rows if r["method"] == "exact"}
    for row in rows:
        found = exact_rows[row["lecture_rooms"], row["extra_like"]]
        if row["points"] and found["bound"]:
            assert int(row["points"]) >= int(found["bound"]), row


def same(made, saved):
    assert made
    assert [{k: str(v) for k, v in row.items()} for row in made] == saved


def test_the_saved_complete_and_rooms_numbers_are_true(faculty):
    saved = [r for r in read_csv(RESULTS, "complete") if r["seed"] in ("0", "1")]
    same(complete(faculty, Clock(), [0, 1]), saved)
    saved = [r for r in read_csv(RESULTS, "rooms") if r["seed"] in ("0", "1")]
    cheap = [r for r in saved if r["lecture_rooms"] != "9"]  # search needs seconds with 9
    same(rooms(faculty, Clock(), [0, 1], [14, 13, 12, 11, 10]), cheap)
    nine = next(r for r in saved if r["lecture_rooms"] == "9")
    assert nine["diagnose"] == " / ".join(diagnose(with_lecture_rooms(faculty, 9)))


def test_the_saved_comfort_and_week_are_true(faculty):
    saved = {(r["method"], r["steps"], r["seed"]): r for r in read_csv(RESULTS, "comfort")}
    found = search(faculty, 0).timetable
    better = improve(faculty, found, 0, 200_000)
    assert saved["search", "", "0"]["points"] == str(score(faculty, found).points)
    assert saved["improve", "200000", "0"]["points"] == str(better.points)
    made = week(faculty, {"search": found, "improve": found}, 2_000_000)
    shown = [r for r in read_csv(RESULTS, "week") if r["version"] != "improve"]
    same([r for r in made if r["version"] != "improve"], shown)


def test_the_saved_tradeoff_limits_are_true(faculty):
    for row in read_csv(RESULTS, "tradeoff"):
        if row["method"] != "exact":
            continue
        problem = with_lecture_rooms(faculty, int(row["lecture_rooms"]))
        if row["extra_like"]:
            like = next(t for t in faculty.teachers if t.name == row["extra_like"])
            assert scarcest(problem) == like
            problem = one_more(problem, like)
        assert row["rooms_limit"] == str(rooms_limit(problem))
        assert row["people_limit"] == str(people_limit(problem)[0])
        assert row["people_group"] == group_text(problem)


def test_the_saved_answers_about_people_are_true(faculty):
    rows = read_csv(RESULTS, "people")
    assert [r["teacher"] for r in rows] == [t.id for t in faculty.teachers]
    for number, row in enumerate(rows):
        without = replace(
            faculty, teachers=tuple(t for t in faculty.teachers if t.id != row["teacher"])
        )
        assert (row["proof_by"] == "diagnose") == bool(diagnose(without)), row
        if row["proof_by"] == "diagnose":
            assert row["answer"] == "impossible"
            assert row["reason"] == " / ".join(diagnose(without))
        elif number % 10 == 0:  # a few of the timetables are built again
            same(people(faculty, Clock(), range(5), 60, [number]), [row])


def test_without_a_proof_the_answer_is_unknown(monkeypatch):
    pytest.importorskip("ortools")
    import people as module

    from timetabler.exact import ExactResult

    problem = small_case()  # one person, five lectures, six slots
    assert decide(problem, [0], 10)[:2] == ("possible", "search")
    monkeypatch.setattr(module, "search", lambda p, seed: search(p, seed, max_steps=0))
    assert decide(problem, [0], 10)[:2] == ("possible", "exact")
    monkeypatch.setattr(module, "exact", lambda p, **k: ExactResult((), None, 0, False, False))
    assert decide(problem, [0], 10) == ("unknown", "", "")


def test_the_week_shows_the_median_section(faculty):
    problem = small_case()
    full = search(problem, 0).timetable
    assert median_section(problem, full) == "S0"  # nothing missing anywhere: the first
    some = [p for p in full if p.lesson.section in ("S3", "S4")]
    assert median_section(problem, some) == "S0"  # 1, 1, 1, 0, 0: the median is 1
    some = [p for p in full if p.lesson.section in ("S0", "S1", "S2")]
    assert median_section(problem, some) == "S0"  # 0, 0, 0, 1, 1
    some = [p for p in full if p.lesson.section in ("S0", "S1")]
    assert median_section(problem, some) == "S2"  # 0, 0, 1, 1, 1


@pytest.fixture
def copy(tmp_path):
    shutil.copytree(RESULTS, tmp_path / "results")
    return tmp_path / "results"


def change(folder, name, column, value, where=lambda row: True):
    from outputs import write_csv

    rows = read_csv(folder, name)
    next(r for r in rows if where(r))[column] = value
    write_csv(folder / f"{name}.csv", rows)


def test_the_saved_summary_is_the_report_of_the_saved_files(copy):
    saved = (copy / "summary.md").read_bytes()
    assert report.main(["--results", str(copy)]) == 0
    assert (copy / "summary.md").read_bytes() == saved


@pytest.mark.parametrize(
    "name, column, table",
    [
        ("complete", "missing", "complete"),
        ("rooms", "missing", "rooms"),
        ("comfort", "gaps", "comfort"),
        ("tradeoff", "points", "tradeoff"),
        ("people", "answer", "people"),
    ],
)
def test_a_changed_value_changes_the_table(copy, tmp_path, name, column, table):
    readme = tmp_path / "README.md"
    readme.write_text(f"a\n<!-- table:{table} -->\nold\n<!-- /table -->\nz\n", encoding="utf-8")
    arguments = ["--results", str(copy), "--readme", str(readme)]
    assert report.main(arguments) == 0
    before = readme.read_text(encoding="utf-8")
    assert before.startswith("a\n<!-- table:") and before.endswith("<!-- /table -->\nz\n")
    assert "old" not in before
    change(copy, name, column, "777")
    assert report.main(arguments) == 0
    assert "777" in readme.read_text(encoding="utf-8")
    assert "777" in (copy / "summary.md").read_text(encoding="utf-8")


def test_the_readme_tables_are_shorter_than_those_of_the_summary(copy):
    short, whole = report.readme_tables(copy), report.complete_table(copy)
    head = short["complete"].splitlines()[0]
    assert "free days" in head and "days off" not in head and "broken rules" not in head
    assert "broken rules" in whole and "days off" in whole
    assert short["comfort"].splitlines()[0] == (
        "| method | empty slots between classes | first or last slot | above the even share "
        "| room changes | points | average seconds |"
    )
    assert "| runs | missing |" in report.comfort_table(copy)
    change(copy, "seconds", "seconds", "1000", lambda r: r["item"] == "exact")
    assert "| 55 | 1000.00 |" in report.comfort_table(copy, short=True)
    change(copy, "seconds", "seconds", "1000", lambda r: r["experiment"] == "comfort")
    assert "| 100.02 |" in report.comfort_table(copy, short=True)  # the mean, not the median


def test_a_table_shows_the_right_row(copy):
    change(copy, "rooms", "missing", "555", lambda r: r["solver"] == "search")
    first = report.rooms_table(copy).splitlines()[2].split("|")
    assert first[1].strip() == "14"
    assert "555" in first[3] and "555" not in first[2]


@pytest.mark.parametrize("name", ["tradeoff", "week"])
def test_the_figures_follow_the_files(copy, name):
    assert plots.main(["--results", str(copy)]) == 0
    before = (copy / "figures" / f"{name}.png").read_bytes()
    assert plots.main(["--results", str(copy)]) == 0
    assert (copy / "figures" / f"{name}.png").read_bytes() == before
    assert len(before) <= 100_000
    if name == "week":
        change(copy, name, "course", "XXX999", lambda r: r["course"])
    else:
        # inside the range of the axis, so only the dot itself can change the picture
        change(copy, name, "points", "30", lambda r: r["method"] == "improve")
    assert plots.main(["--results", str(copy)]) == 0
    assert (copy / "figures" / f"{name}.png").read_bytes() != before


def test_a_missing_file_is_named(copy, capsys):
    (copy / "rooms.csv").unlink()
    (copy / "week.csv").unlink()
    assert report.main(["--results", str(copy)]) == 1
    assert "rooms.csv is missing" in capsys.readouterr().err
    assert plots.main(["--results", str(copy)]) == 1
    assert "--only comfort" in capsys.readouterr().err
