"""Run the experiments: python experiments/run.py [--only complete,rooms] [--quick] [--out DIR]

One CSV file per experiment, the same numbers on every run (seeds are fixed). Times go to
seconds.csv, versions and options to setup.json. One exact solve at a time, with 2 workers.
--quick runs a few small cases, to see that everything works; its numbers mean nothing.
"""

import argparse
import sys
from pathlib import Path

from comfort import comfort, week
from outputs import FACULTY, RESULTS, Clock, save_setup, write_csv
from people import people
from solvers import complete, rooms
from tradeoff import tradeoff

from timetabler.model import load

FULL = {
    "complete": {"seeds": 20},
    "rooms": {"seeds": 10, "lecture_rooms": [14, 13, 12, 11, 10, 9]},
    "comfort": {"seeds": 10, "steps": [200_000, 2_000_000], "time_limit": 400},
    "tradeoff": {
        "seeds": 10,
        "steps": 200_000,
        "lecture_rooms": list(range(10, 21)),
        "time_limit": 400,
    },
    "people": {"seeds": 5, "time_limit": 400},
}
QUICK = {
    "complete": {"seeds": 2},
    "rooms": {"seeds": 1, "lecture_rooms": [14, 10]},
    "comfort": {"seeds": 2, "steps": [1_000, 3_000], "time_limit": 0.2},
    "tradeoff": {"seeds": 1, "steps": 1_000, "lecture_rooms": [14, 20], "time_limit": 0.2},
    "people": {"seeds": 1, "time_limit": 1, "teachers": [0, 3]},
}


def run(name, problem, clock, options, out):
    seeds = range(options["seeds"])
    if name == "complete":
        write_csv(out / "complete.csv", complete(problem, clock, seeds))
    elif name == "rooms":
        write_csv(out / "rooms.csv", rooms(problem, clock, seeds, options["lecture_rooms"]))
    elif name == "comfort":
        steps = options["steps"]
        rows, first = comfort(problem, clock, seeds, steps, options["time_limit"])
        write_csv(out / "comfort.csv", rows)
        write_csv(out / "week.csv", week(problem, first, steps[-1]))
    elif name == "tradeoff":
        tradeoff(
            problem,
            clock,
            options["lecture_rooms"],
            seeds,
            options["steps"],
            options["time_limit"],
            saved=lambda rows: write_csv(out / "tradeoff.csv", rows),
        )
    else:
        found = people(problem, clock, seeds, options["time_limit"], options.get("teachers"))
        write_csv(out / "people.csv", found)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="comma separated: " + ", ".join(FULL))
    parser.add_argument("--quick", action="store_true", help="small cases only")
    parser.add_argument("--out", type=Path, help="folder for the results (default: results)")
    args = parser.parse_args(argv)
    names = args.only.split(",") if args.only else list(FULL)
    unknown = [n for n in names if n not in FULL]
    if unknown:
        parser.error(f"unknown experiment: {', '.join(unknown)}")
    if args.quick and args.out is None:
        parser.error("--quick needs --out: it must not replace the real results")
    out = args.out or RESULTS
    options = QUICK if args.quick else FULL
    problem = load(FACULTY)
    for name in names:
        clock = Clock()
        print(f"{name} ...", flush=True)
        run(name, problem, clock, options[name], out)
        clock.save(out, [name])
        save_setup(out, {name: options[name] | {"workers": 2, "quick": args.quick}})
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
