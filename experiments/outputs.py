"""Where results are written and read: CSV files with LF line ends, times and setup apart."""

import csv
import json
import platform
import time
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACULTY = ROOT / "data" / "faculty"
RESULTS = ROOT / "results"


class MissingResults(Exception):
    """A CSV file that a table or figure needs has not been made."""


def write_csv(path, rows):
    """One line per dict; the columns are the keys of the first one."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(folder, name):
    path = Path(folder) / f"{name}.csv"
    if path.is_file():
        with open(path, encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        if rows:
            return rows
    # week.csv and week figure come from the comfort experiment
    experiment = "comfort" if name == "week" else name
    raise MissingResults(
        f"{path.name} is missing or empty in {path.parent.name}/: "
        f"run python experiments/run.py --only {experiment}"
    )


class Clock:
    """Seconds of each step. They differ between runs, so they never go into the result files."""

    def __init__(self):
        self.rows = []

    @contextmanager
    def time(self, experiment, item, seed=""):
        began = time.perf_counter()
        yield
        seconds = f"{time.perf_counter() - began:.3f}"
        self.rows.append({"experiment": experiment, "item": item, "seed": seed, "seconds": seconds})

    def save(self, folder, ran):
        """Replace the rows of the experiments that ran, keep the others."""
        path = Path(folder) / "seconds.csv"
        old = []
        if path.is_file():
            old = [r for r in read_csv(folder, "seconds") if r["experiment"] not in ran]
        if old or self.rows:
            write_csv(path, old + self.rows)


def save_setup(folder, options):
    """Versions and, per experiment, the options it was last run with."""
    path = Path(folder) / "setup.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    versions = {"python": platform.python_version(), "system": platform.system()}
    for package in ("ortools", "matplotlib"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    setup = {"versions": versions, "options": {**old.get("options", {}), **options}}
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(setup, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
