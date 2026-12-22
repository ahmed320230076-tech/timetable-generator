"""Turn the CSV files into tables: results/summary.md and the table blocks of the README.

python experiments/report.py [--results DIR] [--readme FILE]
A block "<!-- table:NAME --> ... <!-- /table -->" gets the table of that name.
"""

import argparse
import re
import sys
from pathlib import Path
from statistics import fmean, median

from outputs import RESULTS, ROOT, MissingResults, read_csv

BLOCK = re.compile(r"(<!-- table:([\w-]+) -->\n).*?(<!-- /table -->)", re.DOTALL)


def spread(rows, column):
    """Median over the seeds, with the range if the seeds differ."""
    values = [float(r[column]) for r in rows if r[column] != ""]
    if not values:
        return "-"
    low, high = min(values), max(values)
    text = f"{median(values):g}"
    return text if low == high else f"{text} ({low:g} to {high:g})"


def table(head, rows):
    lines = [head, ["---"] * len(head), *rows]
    return "".join("| " + " | ".join(str(cell) for cell in line) + " |\n" for line in lines)


def grouped(rows, *columns):
    """{values of the columns: rows}, in the order of the file."""
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[c] for c in columns), []).append(row)
    return groups


def complete_table(folder, short=False):
    out = []
    for (solver, days_off), rows in grouped(read_csv(folder, "complete"), "solver",
                                            "days_off").items():  # fmt: skip
        whole = sum(r["missing"] == "0" for r in rows)
        broken = [] if short else [spread(rows, "broken_rules")]
        out.append(
            [solver, days_off, spread(rows, "missing"), spread(rows, "unqualified")]
            + [*broken, f"{whole} of {len(rows)}"]
        )
    head = ["solver", "free days" if short else "days off", "missing classes"]
    head += ["given to an unqualified person", *([] if short else ["broken rules"])]
    return table([*head, "runs with nothing missing"], out)


def rooms_table(folder):
    rows = read_csv(folder, "rooms")
    solvers = list(dict.fromkeys(r["solver"] for r in rows))
    out, reasons = [], []
    for (count,), mine in grouped(rows, "lecture_rooms").items():
        line = [count]
        for solver in solvers:
            runs = [r for r in mine if r["solver"] == solver]
            line.append(spread(runs, "missing"))
        out.append(line)
        if mine[0]["diagnose"]:
            reasons.append(f"With {count} lecture rooms diagnose says: {mine[0]['diagnose']}.\n")
    head = ["lecture rooms"] + [f"missing, {s}" for s in solvers]
    return "\n".join([table(head, out), *reasons])


def comfort_table(folder, short=False):
    """`short`: for the README, with the time taken and without what is zero after search."""
    out, proofs, unchanged = [], [], False
    seconds = read_csv(folder, "seconds") if short else []
    for (method, steps), rows in grouped(read_csv(folder, "comfort"), "method", "steps").items():
        name = f"{method}, {int(steps):,} steps" if steps else method
        columns = ("missing", "gaps", "edges", "over", "day_off", "room_changes", "points")
        if short:
            item = f"{method}, {steps} steps (without search)" if steps else method
            took = fmean(
                float(r["seconds"])
                for r in seconds
                if r["experiment"] == "comfort" and r["item"] == item
            )
            columns = ("gaps", "edges", "over", "room_changes", "points")
            out.append([name, *(spread(rows, c) for c in columns), f"{took:.2f}"])
        else:
            out.append([name, len(rows)] + [spread(rows, c) for c in columns])
        unchanged |= spread(rows, "room_changes") == "-"
        if method == "exact":
            row = rows[0]
            if row["proven"] == "True":
                proofs.append(
                    f"Proven: no complete timetable has fewer than {row['bound']} points."
                )
            else:
                proofs.append(f"Not proven: the exact solver's lower bound is {row['bound']}.")
    if unchanged:
        proofs.append(
            "Room changes are not given for the exact timetable: they cost no points, so they "
            "differ between runs of the solver."
        )
    if short:
        proofs.append("The seconds of improve do not include the search before it.")
        head = ["method", "empty slots between classes", "first or last slot"]
        head += ["above the even share", "room changes", "points", "average seconds"]
    else:
        head = ["method", "runs", "missing", "gaps", "first or last slot", "over the share"]
        head += ["on a day off", "room changes", "points"]
    return "\n".join([table(head, out), *(p + "\n" for p in proofs)])


def _exact_cells(row):
    points = row["points"] or "-"
    return [points, row["bound"] or "-", "yes" if row["proven"] == "True" else "no"]


def _tradeoff_lines(rows):
    for (count, like), mine in grouped(rows, "lecture_rooms", "extra_like").items():
        improved = [r for r in mine if r["method"] == "improve"]
        exact = next((r for r in mine if r["method"] == "exact"), None)
        if exact is None:  # the run was stopped in the middle of this faculty
            continue
        head = [count, exact["rooms_limit"], exact["people_limit"]]
        yield like, head + [spread(improved, "points"), *_exact_cells(exact)]


def _head(rows):
    steps = next(int(r["steps"]) for r in rows if r["method"] == "improve")
    head = ["lecture rooms", "rooms limit", "people limit", f"improve, {steps:,} steps"]
    return [*head, "exact", "lower bound", "proven"]


def tradeoff_table(folder):
    rows = read_csv(folder, "tradeoff")
    out = [line for like, line in _tradeoff_lines(rows) if not like]
    head = _head(rows)
    groups = dict.fromkeys(
        r["people_group"] for r in rows if r["method"] == "exact" and not r["extra_like"]
    )
    # The group does not depend on the number of lecture rooms.
    text = "".join(f"The people who are short: {g.replace('; ', ';' + chr(10))}.\n" for g in groups)
    return table(head, out) + "\n" + text


def whatif_table(folder):
    rows = read_csv(folder, "tradeoff")
    lines = list(_tradeoff_lines(rows))
    out = []
    for like, line in lines:
        if like:
            before = next(x for k, x in lines if not k and x[0] == line[0])
            out += [["as it is", *before], [f"one more like {like}", *line]]
    if not out:
        return "The people were never the limit, so no what-if was run.\n"
    return table(["people", *_head(rows)], out)


def people_table(folder):
    rows = read_csv(folder, "people")
    count = grouped(rows, "answer", "proof_by")
    out = [[answer, how or "-", len(mine)] for (answer, how), mine in count.items()]
    text = table(["a complete timetable without this person", "proof by", "people"], out)
    needed = [r for r in rows if r["answer"] != "possible"]
    if needed:
        text += "\n" + table(
            ["absent", "answer", "why"],
            [[r["name"], r["answer"], r["reason"] or r["proof_by"] or "-"] for r in needed],
        )
    return text


TABLES = {
    "complete": ("Who places every class", complete_table),
    "rooms": ("Fewer lecture rooms", rooms_table),
    "comfort": ("How comfortable the week is", comfort_table),
    "tradeoff": ("What a lecture room is worth", tradeoff_table),
    "whatif": ("One more person where the people are the limit", whatif_table),
    "people": ("One person absent", people_table),
}

WORDS = """## What a word means

- **original**: the solver of the course project as handed in; "names trimmed" repairs only the
  spaces around course names. **greedy** places the hardest classes first and never takes one out.
  **search** takes classes out again when that makes room. **improve** moves and swaps classes to
  lower the points. **exact** is the CP-SAT solver, which also proves a lower bound.
- **missing**: classes of the week that are in no slot. **broken rules**: sentences of the
  independent checker; each missing class is one.
- **days off**: each teacher's wish not to teach on one day, kept or ignored.
- **points**: 3 for each empty slot between two classes of a section, 1 for a class in the first or
  last slot of a day, 2 for a class above the even share of a day, 4 for a class on the teacher's
  day off. Fewer is better. **room changes** are counted but cost nothing.
- **rooms limit**: lectures that cannot be in a middle slot (not first or last of the day) because
  the lecture rooms are full there. **people limit**: classes that cannot be in a middle slot
  because the qualified people have too few free middle slots (maximum flow). No complete
  timetable has fewer points than either.
- **proven**: the exact solver showed that no complete timetable has fewer points.
- A cell is the median over the seeds, with the range in brackets if the seeds differ.
"""


def readme_tables(folder):
    """The tables of the README: two are shorter there than in the summary."""
    tables = {name: make(folder) for name, (_, make) in TABLES.items()}
    short = {"complete": complete_table, "comfort": comfort_table}
    return tables | {name: make(folder, short=True) for name, make in short.items()}


def summary(tables):
    parts = ["# Results\n\nMade by `experiments/report.py` from the CSV files in this folder.\n"]
    parts += [f"## {TABLES[name][0]}\n\n{text}" for name, text in tables.items()]
    return "\n".join([*parts, WORDS])


def fill_readme(text, tables):
    def block(match):
        name = match.group(2)
        if name not in tables:
            raise MissingResults(f"the README asks for an unknown table: {name}")
        return match.group(1) + tables[name] + match.group(3)

    return BLOCK.sub(block, text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--readme", type=Path, help="default: README.md, for the real results")
    args = parser.parse_args(argv)
    readme = args.readme
    if readme is None and args.results.resolve() == RESULTS:
        readme = ROOT / "README.md"
    try:
        tables = {name: make(args.results) for name, (_, make) in TABLES.items()}
        if readme is not None:
            old = readme.read_text(encoding="utf-8")
            new = fill_readme(old, readme_tables(args.results))
            if new != old:
                readme.write_text(new, encoding="utf-8", newline="\n")
    except MissingResults as error:
        print(error, file=sys.stderr)
        return 1
    path = args.results / "summary.md"
    path.write_text(summary(tables), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
