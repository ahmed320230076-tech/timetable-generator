"""Keeping a downloaded CSV harmless in a spreadsheet, and reading it back unchanged.

A spreadsheet runs a cell that starts with = + - or @ as a formula, and the names in the file
come from whoever wrote the input. An apostrophe in front makes it a text.
"""

import csv
import io
import re
from dataclasses import replace

from timetabler.records import Lesson

# Apostrophes are counted too, so that taking one away always undoes adding one.
RISKY = re.compile(r"'*[=+\-@\t\r]")


def guard(text):
    """The same CSV with every risky cell prefixed."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in csv.reader(io.StringIO(text, newline="")):
        writer.writerow(f"'{cell}" if RISKY.match(cell) else cell for cell in row)
    return out.getvalue()


def plain(timetable):
    """A parsed timetable with the prefixes of `guard` taken off again."""

    def bare(cell):
        return cell[1:] if cell.startswith("'") and RISKY.match(cell) else cell

    return [
        replace(
            placed,
            lesson=Lesson(
                bare(placed.lesson.section), bare(placed.lesson.course), placed.lesson.kind
            ),
            slot=bare(placed.slot),
            room=bare(placed.room),
            teacher=bare(placed.teacher),
        )
        for placed in timetable
    ]
