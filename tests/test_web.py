"""The server: what it answers, what it refuses, and that it keeps nothing."""

import csv
import io
import re
import sys

import pytest
from builders import FACULTY, files, good, small, small_files

pytest.importorskip("flask")

from werkzeug.test import EnvironBuilder

from timetabler.cli import main
from timetabler.model import FILES, load
from timetabler.solve import solve
from timetabler.timetable_csv import parse_timetable, to_csv
from timetabler.web import inputs
from timetabler.web.app import create_app
from timetabler.web.cells import guard, plain


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


def uploads(texts, rename=str):
    return [
        (io.BytesIO(t if isinstance(t, bytes) else t.encode()), rename(n)) for n, t in texts.items()
    ]


def ask(client, texts=None, address="/api/solve", **fields):
    if texts is not None:
        fields["files"] = texts if isinstance(texts, list) else uploads(texts)
    return client.post(address, data=fields, content_type="multipart/form-data")


def refused(response, status=400):
    assert response.status_code == status, response.get_data(as_text=True)[:300]
    return response.get_json()["errors"]


@pytest.fixture(scope="module")
def sample(client):
    return ask(client, sample="1", steps="2000", seed="3").get_json()


def test_the_sample_is_solved_and_judged(sample):
    total = len(load(FACULTY).lessons)
    assert sample["placed"] == sample["total"] == total == len(sample["rows"])
    assert sample["broken"] == sample["reasons"] == [] and sample["impossible"] == ""
    assert sample["warnings"] and sample["seconds"] >= 0
    assert set(sample["score"]) == {"gaps", "edges", "over", "day_off", "points"}
    assert len(sample["times"]) * len(sample["days"]) == len(load(FACULTY).slots)


def test_the_same_seed_gives_what_the_command_line_gives(sample, tmp_path):
    out = tmp_path / "week.csv"
    assert main(["solve", str(FACULTY), "--seed", "3", "--steps", "2000", "-o", str(out)]) == 0
    assert sample["csv"] == out.read_text(encoding="utf-8")


def test_uploaded_files_give_what_the_sample_gives(client, sample):
    texts = {name: (FACULTY / name).read_bytes() for name in FILES}
    texts["Rooms.csv"] = b"\xef\xbb\xbf" + texts["Rooms.csv"].replace(b"\n", b"\r\n")
    assert ask(client, texts, steps="2000", seed="3").get_json()["csv"] == sample["csv"]


def test_the_five_files_of_the_sample_can_be_downloaded(client):
    for name in FILES:
        response = client.get(f"/sample/{name}")
        assert response.status_code == 200 and response.mimetype == "text/csv"
        assert response.headers["Content-Disposition"] == f"attachment; filename={name}"
        assert response.data == (FACULTY / name).read_bytes()
        response.close()


def test_nothing_but_the_five_sample_files_is_served(client, tmp_path, monkeypatch):
    for name in ("Rooms.csv", "rooms.csv.bak", "secret.txt"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    monkeypatch.setattr(inputs, "sample_folder", lambda: tmp_path)
    for name in ("secret.txt", "rooms.csv.bak", "rooms.csv", "..%2Frooms.csv", ""):
        assert client.get(f"/sample/{name}").status_code == 404, name


def test_options_reach_the_solver(client):
    for keep in ("1", "0"):
        answer = ask(client, small_files(), seed="4", steps="500", keep_days_off=keep).get_json()
        expected = solve(small(), 4, 500, keep == "1")
        assert answer["csv"] == to_csv(small(), expected.timetable)


def test_a_path_in_a_file_name_is_ignored_and_other_names_are_not_repeated(client):
    texts = small_files()
    paths = uploads(texts, lambda name: f"..\\..\\x/../{name.upper()}")
    assert ask(client, paths).get_json()["placed"] == 4
    strange = uploads({"<img src=x>.csv": "a", "../../evil.py": "b"})
    errors = refused(ask(client, uploads(texts) + strange))
    assert errors == [f"2 of the files have other names than {', '.join(FILES)}"]
    twice = uploads(texts) + uploads({"Rooms.csv": texts["Rooms.csv"]})
    assert refused(ask(client, twice)) == ["Rooms.csv: uploaded twice"]


def test_every_problem_of_the_files_comes_back_at_once(client):
    texts = small_files()
    texts["Rooms.csv"] = "RoomID,Type,Capacity\nL1,Hall,many\n"
    texts["Courses.csv"] = texts["Courses.csv"].encode("utf-16")
    del texts["Sections.csv"]
    errors = refused(ask(client, texts))
    assert errors[0] == "Courses.csv: not a UTF-8 text file"
    assert "Sections.csv: missing file" in errors
    assert any("unknown Type" in e for e in errors) and any("whole number" in e for e in errors)


def test_an_upload_above_2_mb_is_refused(client):
    texts = small_files()
    texts["Rooms.csv"] += "\n" * inputs.MAX_UPLOAD
    assert "2 MB" in refused(ask(client, texts), 413)[0]


@pytest.mark.parametrize(
    "changed, message",
    [
        (dict(sections=[(f"S{n}", 1, ("MATH",)) for n in range(3001)]), "classes a week: 3,001"),
        (dict(slots=(17, 1)), "TimeSlots.csv, line 18: more than 16 time slots on Sunday"),
        (dict(rooms=[(f"R{n}", "Lab", 9) for n in range(1001)]), "rooms: 1,001"),
    ],
)
def test_sizes_that_would_exhaust_the_solver_are_refused(client, changed, message):
    base = dict(courses=[("MATH", "Lecture")], teachers=[("T1", "Ada", ("MATH",), None)])
    base |= dict(rooms=[("L1", "Lecture", 80)], sections=[("A", 1, ("MATH",))])
    assert message in refused(ask(client, files(**base | changed)))[0]


@pytest.mark.parametrize(
    "fields, message",
    [
        (dict(speed="9"), "unknown option: speed"),
        (dict(seed="x"), "seed must be"),
        (dict(seed="9" * 5000), "seed must be"),
        (dict(steps="2000001"), "steps must be"),
        (dict(steps="-1"), "steps must be"),
        (dict(keep_days_off="yes"), "keep_days_off must be"),
        (dict(sample="yes"), "sample must be"),
        (dict(other=(io.BytesIO(b"x"), "Rooms.csv")), "unknown option: other"),
    ],
)
def test_options_that_are_not_understood_are_refused(client, fields, message):
    assert message in refused(ask(client, small_files(), **fields))[0]


def test_the_sample_and_files_together_are_refused(client):
    assert "not both" in refused(ask(client, small_files(), sample="1"))[0]
    assert "Rooms.csv: missing file" in refused(ask(client))


def test_an_impossible_problem_is_answered_with_the_reason(client):
    texts = small_files()
    texts["Rooms.csv"] = "RoomID,Type,Capacity\nL1,Lecture,80\n"
    answer = ask(client, texts).get_json()
    assert answer["placed"] == 0 and answer["rows"] == []
    assert "no lab room" in answer["impossible"] and answer["reasons"]


def test_missing_lessons_are_counted_and_explained(client):
    texts = files(
        slots=(1,),
        courses=[("MATH", "Lecture and Lab")],
        teachers=[("T1", "Ada", ("MATH",), None)],
        rooms=[("L1", "Lecture", 80), ("B1", "Lab", 80)],
        sections=[("A", 1, ("MATH",))],
    )
    answer = ask(client, texts).get_json()
    assert (answer["placed"], answer["total"]) == (1, 2)
    assert "missing from the timetable" in answer["broken"][0]
    assert any("only 1 time slots" in reason for reason in answer["reasons"])


def pins(rows):
    out = io.StringIO()
    names = ["SectionID", "CourseID", "Type", "TimeSlotID", "RoomID", "InstructorID"]
    writer = csv.writer(out)
    writer.writerow(names)
    for row in rows:
        writer.writerow(row[k] for k in ("section", "course", "kind", "slot", "room", "teacher"))
    return out.getvalue()


def test_pinned_lessons_stay_where_they_are(client, sample):
    chosen = sample["rows"][::40]
    again = ask(client, sample="1", seed="9", steps="2000", pinned=pins(chosen)).get_json()
    assert again["broken"] == [] and again["csv"] != sample["csv"]
    assert all(row in again["rows"] for row in chosen)


def test_pins_that_break_a_rule_are_refused_with_the_sentence(client):
    row = dict(section="A", course="MATH", kind="Lecture", slot="TS0", room="L2", teacher="T1")
    clash = dict(row, section="B", room="L1")
    errors = refused(ask(client, small_files(), pinned=pins([row, clash])))
    assert errors == ["pinned: B, MATH lecture: Ada already teaches on Sunday 9:00"]
    free = dict(row, slot="TS3", teacher="T2")  # Bob is off on Monday
    assert "does not teach" in refused(ask(client, small_files(), pinned=pins([free])))[0]
    kept = ask(client, small_files(), pinned=pins([free]), keep_days_off="0").get_json()
    assert any(r["slot"] == "TS3" and r["teacher"] == "T2" for r in kept["rows"])
    assert "missing column" in refused(ask(client, small_files(), pinned="a,b\n1,2\n"))[0]


def test_cells_that_a_spreadsheet_would_run_are_harmless_and_read_back(client):
    texts = small_files()
    for name in ("Instructor.csv", "Sections.csv"):
        texts[name] = texts[name].replace("Ada", "=HYPERLINK(1)").replace("\nA,", "\n+A,")
    answer = ask(client, texts).get_json()
    cells = [cell for row in csv.reader(io.StringIO(answer["csv"])) for cell in row]
    assert "'+A" in cells and "'=HYPERLINK(1)" in cells
    assert not any(cell.startswith(("=", "+", "-", "@")) for cell in cells)
    back = plain(parse_timetable(answer["csv"]))
    assert {p.lesson.section for p in back} == {"+A", "B"}
    again = ask(client, texts, pinned=answer["csv"]).get_json()
    assert again["csv"] == answer["csv"]
    week = calendar(client, texts, timetable=answer["csv"], section="+A")
    assert week.status_code == 200


@pytest.mark.parametrize("cell", ["=1", "+1", "-1", "@a", "'=1", "''-", "'x", "a=b", ""])
def test_guarding_a_cell_can_always_be_undone(cell):
    text = f'SectionID,CourseID,Type,TimeSlotID,RoomID,InstructorID\n"{cell}",c,Lab,t,r,i\n'
    guarded = guard(text)
    assert not re.search(r"^[=+\-@]", guarded.splitlines()[1])
    assert plain(parse_timetable(guarded))[0].lesson.section == cell


def calendar(client, texts=None, **fields):
    fields = {"first_day": "2026-09-20", "weeks": "14", "section": "A"} | fields
    fields = {name: value for name, value in fields.items() if value is not None}
    return ask(client, texts, "/api/calendar", **fields)


def test_the_calendar_of_what_was_chosen(client):
    week = to_csv(small(), good())
    response = calendar(client, small_files(), timetable=week)
    assert response.status_code == 200 and response.mimetype == "text/calendar"
    assert response.headers["Content-Disposition"] == 'attachment; filename="timetable.ics"'
    assert response.data.count(b"BEGIN:VEVENT") == 3
    one = calendar(client, small_files(), timetable=week, section=None, teacher="T3")
    assert one.data.count(b"BEGIN:VEVENT") == 1 and b"COUNT=14" in one.data


@pytest.mark.parametrize(
    "fields, message",
    [
        (dict(section=None), "exactly one"),
        (dict(room="L1"), "exactly one"),
        (dict(section="Z"), "no section Z"),
        (dict(first_day="soon"), "first_day"),
        (dict(weeks="0"), "weeks must be"),
        (dict(weeks=None), "weeks is missing"),
        (dict(timetable=""), "timetable is missing"),
        (dict(timetable=to_csv(small(), good() + good()[:1])), "2 times"),
        (dict(colour="red"), "unknown option"),
    ],
)
def test_a_calendar_that_cannot_be_written_says_why(client, fields, message):
    fields = {"timetable": to_csv(small(), good())} | fields
    assert any(message in error for error in refused(calendar(client, small_files(), **fields)))


@pytest.mark.parametrize(
    "address",
    [
        "/",
        "/static/app.js",
        "/static/week.js",
        "/static/style.css",
        "/sample/Rooms.csv",
        "/nothing",
    ],
)
def test_every_answer_has_the_security_headers(client, address):
    for response in (client.get(address), ask(client, speed="1")):
        policy = response.headers["Content-Security-Policy"]
        assert policy.startswith("default-src 'self';")
        assert set(re.findall(r"'[^']+'", policy)) == {"'self'"}
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert "Access-Control-Allow-Origin" not in response.headers


def test_the_page_has_nothing_inline_and_no_debugger(client):
    page = client.get("/").get_data(as_text=True)
    assert not re.search(r"<script(?![^>]*\bsrc=)|<style|\sstyle=|\son\w+=|https?://", page)
    scripts = re.findall(r'<script src="([^"]+)"', page)
    script = "".join(client.get(f"/{name}").get_data(as_text=True) for name in scripts)
    assert len(scripts) == 2 and "function showWeek" in script
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(", script)
    assert not create_app().debug


def test_more_possible_choices_than_the_server_can_hold_are_refused(client, monkeypatch):
    def never(*args):
        raise AssertionError("the solver was started")

    monkeypatch.setattr("timetabler.web.app.solve", never)
    texts = files(
        slots=(3,),
        courses=[("MATH", "Lecture")],
        teachers=[(f"T{n}", "Ada", ("MATH",), None) for n in range(1000)],
        rooms=[("L1", "Lecture", 80)],
        sections=[(f"S{n}", 1, ("MATH",)) for n in range(1001)],
    )
    assert refused(ask(client, texts)) == [
        "too many possible choices of time and teacher: 3,003,000, "
        "the web page takes at most 3,000,000"
    ]


@pytest.mark.parametrize(
    "host", ["evil.test:8000", "localhost.evil.example", "127.0.0.1.evil.example:8000"]
)
def test_a_foreign_host_name_is_refused(client, host):
    response = client.post("/api/solve", data={"sample": "1"}, headers={"Host": host})
    assert "127.0.0.1" in refused(response)[0]


def test_nothing_is_written_to_disk(client):
    texts = small_files()
    texts["Rooms.csv"] += "\n" * 700_000  # Werkzeug would put this much in a temporary file
    week = dict(timetable=to_csv(small(), good()), section="A", first_day="2026-09-20", weeks="2")
    # Built before watching: the test client itself spools a large body to a temporary file.
    requests = [
        EnvironBuilder(path=path, method="POST", data=dict(files=uploads(texts), **fields))
        for path, fields in (("/api/solve", {"pinned": "\n" * 700_000}), ("/api/calendar", week))
    ]
    environments = [request.get_environ() for request in requests]
    written, watching = [], [True]

    def watch(event, args):
        if not watching:
            return
        if event == "open" and isinstance(args[2], int) and args[2] & 3:  # not read only
            written.append(args[0])
        elif event.startswith(("tempfile.", "os.mkdir", "os.rename", "shutil.")):
            written.append(event)

    sys.addaudithook(watch)  # cannot be removed again, only silenced
    try:
        for environment in environments:
            assert client.open(environment).status_code == 200
    finally:
        watching.clear()
    assert [path for path in written if "__pycache__" not in str(path)] == []


def test_serve_listens_on_this_computer_only(monkeypatch, capsys):
    import werkzeug.serving

    seen = {}

    class Server:
        server_port = 1234

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            seen["closed"] = True

    def make(host, port, app, **options):
        seen.update(host=host, port=port)
        return Server()

    monkeypatch.setattr(werkzeug.serving, "make_server", make)
    assert main(["serve"]) == 0
    assert seen == {"host": "127.0.0.1", "port": 8000, "closed": True}
    assert "http://127.0.0.1:1234/" in capsys.readouterr().out


def test_serve_without_flask_says_what_to_install(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "timetabler.web.app", None)
    assert main(["serve", "--port", "0"]) == 2
    assert "pip install timetable-generator[web]" in capsys.readouterr().err
