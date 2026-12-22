"""The pipeline and the command line: exit codes, messages, the same result everywhere."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from builders import FACULTY, files, small, small_files

import timetabler.cli
from timetabler.check import check
from timetabler.cli import main
from timetabler.model import load
from timetabler.search import search
from timetabler.solve import solve
from timetabler.timetable_csv import read_timetable, to_csv


def folder(tmp_path, texts):
    for name, text in texts.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_solve_returns_a_checked_and_scored_result(faculty):
    result = solve(faculty, seed=2, steps=20_000)
    assert result.ok and result.missing == () and result.broken == ()
    assert result.score.points < 250 and result.seconds > 0
    assert solve(faculty, seed=2, steps=20_000).timetable == result.timetable


def test_without_improvement_steps_the_result_is_what_search_found(faculty):
    assert list(solve(faculty, seed=2, steps=0).timetable) == list(search(faculty, 2).timetable)


def test_the_command_line_gives_what_solve_gives_for_the_same_seed(faculty, tmp_path):
    out = tmp_path / "week.csv"
    assert main(["solve", str(FACULTY), "--seed", "3", "--steps", "3000", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == to_csv(faculty, solve(faculty, 3, 3000).timetable)


def test_python_dash_m_passes_the_exit_code_on():
    command = [sys.executable, "-m", "timetabler", "diagnose", "no-such-folder"]
    done = subprocess.run(command, env=_environment(), capture_output=True, text=True)
    assert done.returncode == 2
    assert done.stderr == "error: no-such-folder: not a folder\n"


def _environment(**extra):
    source = str(Path(timetabler.cli.__file__).parents[1])
    return {**os.environ, "PYTHONPATH": source, **extra}


def test_solve_passes_its_options_on():
    pin = solve(small(), seed=5).timetable[0]
    for seed in range(4):
        assert pin in solve(small(), seed, pinned=[pin]).timetable
    free = solve(small(), seed=1, keep_days_off=False)
    assert free.ok
    assert len({solve(small(), seed, steps=0).timetable for seed in range(8)}) > 1


def test_solve_writes_a_timetable_that_check_accepts(tmp_path, capsys):
    out = str(tmp_path / "week.csv")
    assert main(["solve", str(FACULTY), "--steps", "20000", "-o", out]) == 0
    said = capsys.readouterr()
    assert "Placed 341 of 341 lessons" in said.out
    assert "Checked: every lesson placed, no rule broken." in said.out
    warnings = said.err.splitlines()
    assert len(warnings) == 4  # three of them, and how many more there are
    assert warnings[-1].endswith(" more (diagnose lists them all)")
    assert len(said.out.splitlines()) <= 5
    assert main(["check", str(FACULTY), out]) == 0
    assert "Valid: 341 lessons, no rule broken." in capsys.readouterr().out
    assert main(["diagnose", str(FACULTY)]) == 0
    every = [f"warning: {warning}" for warning in load(FACULTY).warnings]
    assert capsys.readouterr().err.splitlines() == every
    assert warnings[:3] == every[:3] and f"and {len(every) - 3} more" in warnings[3]


def test_the_timetable_does_not_depend_on_the_process(tmp_path):
    """Iterating over a set somewhere would show up with another string hash seed."""
    written = []
    for hash_seed in ("1", "2"):
        out = tmp_path / f"{hash_seed}.csv"
        environment = _environment(PYTHONHASHSEED=hash_seed)
        command = [sys.executable, "-m", "timetabler", "solve", str(FACULTY), "--seed", "7"]
        command += ["--steps", "20000", "-o", str(out)]
        subprocess.run(command, env=environment, check=True, capture_output=True)
        written.append(out.read_bytes())
    assert written[0] == written[1]


def test_an_incomplete_timetable_is_never_a_success(tmp_path, capsys):
    where = folder(
        tmp_path,
        files(
            slots=(2,),
            courses=[("C", "Lecture")],
            teachers=[("T1", "Ada", "C", None), ("T2", "Bob", "C", None)],
            rooms=[("R", "Lecture", 9)],
            sections=[(s, 5, "C") for s in "ABC"],
        ),
    )
    assert main(["solve", where, "--steps", "10"]) == 1
    out = capsys.readouterr().out
    assert "Placed 2 of 3 lessons" in out
    assert "NOT a valid timetable, 1 broken rules:" in out
    assert "lecture: missing from the timetable" in out
    assert "3 lecture lessons have 5 students or more" in out
    assert "Checked:" not in out
    assert main(["diagnose", where]) == 1
    assert "No timetable can exist:" in capsys.readouterr().out


def test_an_unsolvable_problem_says_why(tmp_path, capsys):
    texts = small_files()
    texts["Instructor.csv"] = (
        "InstructorID,Name,PreferredSlots,QualifiedCourses\nT1,Ada,Any time,MATH\n"
    )
    assert main(["solve", folder(tmp_path, texts)]) == 1
    out = capsys.readouterr().out
    assert "No timetable exists: A, PHYS lecture: nobody can teach PHYS" in out
    assert "PHYS: 2 lessons a week, but nobody can teach them" in out


def test_check_lists_what_is_broken(tmp_path, capsys):
    where = folder(tmp_path, small_files())
    path = tmp_path / "bad.csv"
    path.write_text(
        "SectionID,CourseID,Type,TimeSlotID,RoomID,InstructorID\nA,MATH,Lecture,TS3,L2,T2\n",
        encoding="utf-8",
    )
    assert main(["check", where, str(path)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("4 broken rules:")
    assert "A, MATH lecture: Bob does not teach on Monday" in out
    assert main(["check", where, str(path), "--ignore-days-off"]) == 1
    assert capsys.readouterr().out.startswith("3 broken rules:")


def test_ignoring_days_off_reaches_the_solver(tmp_path, capsys):
    texts = small_files()
    texts["Instructor.csv"] = (
        "InstructorID,Name,PreferredSlots,QualifiedCourses\n"
        'T1,Ada,Not on Sunday,"MATH,PHYS"\nT2,Bob,Not on Monday,MATH\n'
    )
    texts["TimeSlots.csv"] = "Day,StartTime,EndTime,TimeSlotID\n" + "".join(
        f"Sunday,{9 + p}:00,{10 + p}:00,TS{p}\n" for p in range(4)
    )
    where = folder(tmp_path, texts)
    assert main(["solve", where]) == 1
    assert main(["diagnose", where]) == 1
    capsys.readouterr()
    out = str(tmp_path / "week.csv")
    assert main(["solve", where, "--ignore-days-off", "-o", out]) == 0
    assert "on a teacher's free day" in capsys.readouterr().out
    assert check(timetabler.cli.load(where), read_timetable(out)) == []
    assert main(["diagnose", where, "--ignore-days-off"]) == 0
    assert "Found no proof" in capsys.readouterr().out


def test_diagnose_names_the_irreplaceable(capsys):
    assert main(["diagnose", str(FACULTY)]) == 0
    assert "No timetable without any one of these people: Teacher" in capsys.readouterr().out


def test_exact_option(tmp_path, capsys):
    pytest.importorskip("ortools")
    where = folder(tmp_path, small_files())
    assert main(["solve", where, "--exact", "--time-limit", "10"]) == 0
    assert "points is proven to be the best possible" in capsys.readouterr().out


def test_bad_input_gives_lines_not_tracebacks(tmp_path, capsys):
    where = folder(tmp_path, {**small_files(), "Rooms.csv": ""})
    assert main(["solve", where]) == 2
    assert capsys.readouterr().err == "error: Rooms.csv: the file is empty\n"
    assert main(["check", str(FACULTY), str(tmp_path / "none.csv")]) == 2
    assert "none.csv: No such file or directory" in capsys.readouterr().err
    assert main(["solve", str(FACULTY), "--steps", "0", "-o", str(tmp_path)]) == 2
    assert "error: " in capsys.readouterr().err


@pytest.mark.parametrize("option", [["--steps", "-1"], ["--time-limit", "0"], ["--seed", "x"]])
def test_bad_options_are_refused(option, capsys):
    with pytest.raises(SystemExit) as caught:
        main(["solve", str(FACULTY), *option])
    assert caught.value.code == 2
    assert "error" in capsys.readouterr().err
