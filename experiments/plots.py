"""The two figures, drawn from the CSV files: python experiments/plots.py [--results DIR]

tradeoff.png: points against the number of lecture rooms. week.png: one section, three times.
"""

import argparse
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from outputs import RESULTS, MissingResults, read_csv  # noqa: E402

INK, QUIET, GRID = "#1a1a19", "#5f5e5a", "#e4e3df"
BEST, DOTS, ROOMS, PEOPLE = "#2a78d6", "#eb6834", "#4a3aa7", "#1a1a19"
# Light fills for dark text; the course code is written on every block, colour only repeats it.
FILLS = ("#a9cff2", "#f8c39f", "#a6dfc9", "#f6dc8a", "#e6bfe0", "#cfccc4", "#f4b3b3", "#c6e2f5")
FACULTY_ROOMS = 14  # the lecture rooms of the data as it is


def save(figure, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    # No "Software" entry: the file then changes only when the picture does.
    figure.savefig(path, dpi=100, metadata={"Software": None})
    plt.close(figure)


def tradeoff_figure(rows, path):
    def series(method, column="points", like=False):
        return [
            (int(r["lecture_rooms"]), int(r[column]))
            for r in rows
            if r["method"] == method and bool(r["extra_like"]) == like and r[column] != ""
        ]

    figure, axes = plt.subplots(figsize=(8, 4.8))
    figure.subplots_adjust(left=0.085, right=0.975, top=0.9, bottom=0.11)
    rooms_limit, people_limit = series("exact", "rooms_limit"), series("exact", "people_limit")
    proven = {
        int(r["lecture_rooms"]): r["proven"] == "True"
        for r in rows
        if r["method"] == "exact" and not r["extra_like"]
    }
    best = series("exact")
    top = 1.12 * max(y for _, y in best + series("improve") + rooms_limit + people_limit)
    present = [x for x, _ in best if x == FACULTY_ROOMS]
    if present:
        axes.axvline(FACULTY_ROOMS, color=GRID, linewidth=6, zorder=0)
        axes.text(FACULTY_ROOMS + 0.15, top * 0.96, f"today: {FACULTY_ROOMS} rooms", color=QUIET,
                  va="top")  # fmt: skip
    axes.plot(*zip(*rooms_limit), color=ROOMS, linestyle="--", linewidth=1.5, zorder=1)
    axes.plot(*zip(*people_limit), color=PEOPLE, linestyle=":", linewidth=2, zorder=1)
    axes.plot(*zip(*best), color=BEST, linewidth=2.5, zorder=2)
    for x, y in best:
        face = BEST if proven[x] else "white"
        axes.plot(x, y, "o", markersize=9, color=BEST, markerfacecolor=face,
                  markeredgewidth=2, zorder=3)  # fmt: skip
    seeds = series("improve")
    axes.plot(*zip(*seeds), "o", color=DOTS, markersize=4.5, linestyle="none", zorder=4)

    # Direct labels. The arrows start in empty parts of the plot.
    def label(text, at, where, colour, ha="left"):
        axes.annotate(text, at, where, color=colour, ha=ha, va="center", fontsize=9.5,
                      arrowprops={"arrowstyle": "-", "color": colour, "linewidth": 0.8,
                                  "shrinkB": 5})  # fmt: skip

    first, last = best[0], best[-1]
    runs = sum(x == first[0] for x, _ in seeds)
    kind = "proven best (exact solver)" if all(proven.values()) else (
        "exact solver\nfilled = proven best, open = not proven")  # fmt: skip
    label(kind, first, (first[0] + 0.7, top * 0.93), BEST)
    second = [y for x, y in seeds if x == best[1][0]]
    label(f"improve, {runs} seeds\n(dots)", (best[1][0], max(second)),
          (best[1][0] + 0.55, top * 0.79), "#b0440f")  # fmt: skip
    low = dict(rooms_limit)
    middle = best[1][0]
    label("rooms limit: lecture rooms full\nin every middle slot", (middle, low[middle]),
          (first[0] - 0.1, top * 0.2), ROOMS)  # fmt: skip
    label("people limit: qualified people\nhave too few free middle slots", people_limit[-2],
          (last[0] + 0.4, top * 0.3), PEOPLE, "right")  # fmt: skip
    for x, y in series("exact", like=True):
        like = next(r["extra_like"] for r in rows if r["extra_like"])
        aside = x + 0.22  # beside the point of the faculty as it is, which it would hide
        axes.plot(aside, y, "D", color="#008a17", markersize=7, markeredgecolor="white", zorder=5)
        label(f"one more teacher\nlike {like}: {y}", (aside, y), (x + 0.6, top * 0.82),
              "#006b12")  # fmt: skip

    axes.set_xlim(first[0] - 0.4, last[0] + 0.4)
    axes.set_ylim(0, top)
    axes.set_xticks([x for x, _ in best])
    axes.set_xlabel("lecture rooms")
    axes.set_ylabel("comfort points (fewer are better)")
    axes.set_title("What one lecture room is worth", loc="left", fontsize=13, color=INK)
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    save(figure, path)


def week_figure(rows, path):
    versions = list(dict.fromkeys(r["version"] for r in rows))
    days = list(dict.fromkeys(r["day"] for r in rows if r["day"]))
    starts = {int(r["position"]): r["start"] for r in rows if r["day"]}
    courses = list(dict.fromkeys(r["course"] for r in rows if r["course"]))
    colour = {c: FILLS[n % len(FILLS)] for n, c in enumerate(sorted(courses))}

    figure, panels = plt.subplots(1, len(versions), figsize=(8, 4.1), sharey=True)
    figure.subplots_adjust(left=0.075, right=0.99, top=0.76, bottom=0.17, wspace=0.07)
    for axes, version in zip(panels, versions):
        mine = [r for r in rows if r["version"] == version]
        for r in mine:
            if not r["day"]:
                continue
            x, y = days.index(r["day"]), int(r["position"])
            face = colour[r["course"]] if r["course"] else "#f4f3f0"
            axes.add_patch(Rectangle((x + 0.03, y + 0.03), 0.94, 0.94, color=face, linewidth=0))
            if r["course"]:
                axes.text(x + 0.5, y + 0.4, r["course"], ha="center", va="center", fontsize=6.8,
                          color=INK)  # fmt: skip
                axes.text(x + 0.5, y + 0.68, r["kind"].replace("Lecture", "lect.").lower(),
                          ha="center", va="center", fontsize=6.8, color=QUIET)  # fmt: skip
        steps = mine[0]["steps"]
        title = f"search + improve\n{int(steps):,} steps" if steps else version
        axes.set_title(title, fontsize=10, color=INK)
        missing = [f"{r['course']} {r['kind'].lower()}" for r in mine if not r["day"]]
        note = f"missing ({len(missing)}): {', '.join(missing)}" if missing else "nothing missing"
        axes.text(0, len(starts) + 0.25, textwrap.fill(note, 38), ha="left", va="top",
                  fontsize=8, color=INK)  # fmt: skip
        axes.set_xlim(0, len(days))
        axes.set_ylim(len(starts), 0)
        axes.set_xticks([d + 0.5 for d in range(len(days))], [d[:3] for d in days], fontsize=8)
        axes.xaxis.tick_top()
        axes.tick_params(length=0, pad=2)
        positions = sorted(starts)
        times = [starts[p].rsplit(" ", 1)[0] for p in positions]
        axes.set_yticks([p + 0.5 for p in positions], times, fontsize=8)
        for side in axes.spines.values():
            side.set_visible(False)
    figure.suptitle(f"One week of section {rows[0]['section']}, three timetables", x=0.012,
                    y=0.975, ha="left", fontsize=13, color=INK)  # fmt: skip
    save(figure, path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    try:
        tradeoff, week = read_csv(args.results, "tradeoff"), read_csv(args.results, "week")
    except MissingResults as error:
        print(error, file=sys.stderr)
        return 1
    tradeoff_figure(tradeoff, args.results / "figures" / "tradeoff.png")
    week_figure(week, args.results / "figures" / "week.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
