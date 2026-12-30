# Timetable generator

[![tests](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Makes the weekly timetable of a university faculty and checks it with code that knows nothing
about how it was made. With the exact solver it also says how far a timetable is from the best one
possible.

![The web page: a verdict, four numbers about comfort, and one section's week](docs/page.png)

The sample is one faculty: 341 classes a week for 41 sections, with 56 teachers, 14 lecture rooms,
42 labs and 20 time slots. Each teacher may ask for one free day.

## What I found

1. **My course project said "Success" while more than 100 classes were missing.** In 20 runs it
   left out 103 to 105 of the 341 classes, and gave 20 more to a person who was not qualified. The
   main cause was a space after a comma: with `"MTH111, ACM215"` it looked for a course called
   `" ACM215"`, so 85 classes had no teacher. Nothing checked the result. Now an independent
   checker reads every timetable that the program hands out.
2. **Placing every class was the easy part.** A better search places all 341 in about 0.02
   seconds, in 20 of 20 runs, and keeps every free day. It still can with 10 lecture rooms instead
   of 14. With 9 it is impossible, and the program says why.
3. **The quick answer is close to the best one, and I can say how close.** With 4 seconds of
   improving ("Better" on the web page, `--steps 2000000` on the command line) no section has an
   empty slot between classes or an overfull day. What is left are 63 classes in the first or last
   slot of a day (median of 10 runs). The default takes about half a second and leaves about 70. An
   exact solver, which needs a few minutes at most, proves that 55 is the lowest number possible.
4. **A 15th lecture room helps, a 16th does not.** See below.
5. **14 of the 56 teachers cannot be spared.** As long as everyone keeps their free day, there is
   no complete timetable without any one of them. For each of the other 42 the program found one.

### What is a lecture room worth?

![Comfort points against the number of lecture rooms](results/figures/tradeoff.png)

From 10 to 14 rooms, every extra lecture room saves 10 early or late classes a week, and the 15th
saves 9. After that nothing changes: 46 remain, however many rooms there are. Now the people are
the limit: in seven groups of courses, the few teachers who are qualified do not have enough free
slots in the middle of the day. All of this is with every free day kept.

Both limits, full lecture rooms and too few qualified people, can be calculated in a moment,
without the solver. In all 11 cases the best timetable of the exact solver has exactly as many
points as the higher of the two.

## Results

A class costs points when it makes the week uncomfortable. Fewer points are better.

| What | Points |
|---|---|
| An empty slot between two classes of a section | 3 |
| A class in the first or last slot of a day | 1 |
| A class more on one day than an even spread over the week needs | 2 |
| A class on the teacher's free day (only if free days may be broken) | 4 |

**Original** is my course project as handed in; with "names trimmed" only the spaces are
repaired. **Greedy** places the hardest classes first and never takes one out again. **Search** may
take classes out to make room for others. **Improve** starts from search and makes the week more
comfortable. **Exact** is the solver that proves the best.

**Is every class placed?** 14 lecture rooms, 20 runs each, median and range:

<!-- table:complete -->
| solver | free days | missing classes | given to an unqualified person | runs with nothing missing |
| --- | --- | --- | --- | --- |
| original | kept | 103 (103 to 105) | 20 | 0 of 20 |
| original, names trimmed | kept | 1 (0 to 3) | 0 | 2 of 20 |
| greedy | kept | 0 (0 to 2) | 0 | 15 of 20 |
| greedy | ignored | 0 | 0 | 20 of 20 |
| search | kept | 0 | 0 | 20 of 20 |
| search | ignored | 0 | 0 | 20 of 20 |
<!-- /table -->

**How comfortable is the week?** 14 lecture rooms, free days kept:

<!-- table:comfort -->
| method | empty slots between classes | first or last slot | above the even share | room changes | points | average seconds |
| --- | --- | --- | --- | --- | --- | --- |
| search | 71.5 (57 to 77) | 169.5 (164 to 180) | 41.5 (34 to 48) | 68 (63 to 85) | 457.5 (437 to 495) | 0.03 |
| improve, 200,000 steps | 0 | 70.5 (66 to 73) | 0 | 83 (71 to 95) | 70.5 (66 to 73) | 0.42 |
| improve, 2,000,000 steps | 0 | 63 (61 to 64) | 0 | 84 (77 to 98) | 63 (61 to 64) | 4.04 |
| exact | 0 | 55 | 0 | - | 55 | 56.53 |

Proven: no complete timetable has fewer than 55 points.

Room changes are not given for the exact timetable: they cost no points, so they differ between runs of the solver.

The seconds of improve do not include the search before it.
<!-- /table -->

![One section's week in three timetables](results/figures/week.png)

All tables are in [results/summary.md](results/summary.md), and the answer for each teacher is in
[results/people.csv](results/people.csv).

## Try it

Needs Python 3.11 or newer.

```bash
pip install -e ".[web,exact]"
timetabler serve
```

Then open http://127.0.0.1:8000. You can use the sample or your own five files, look at any
section, teacher or room, pin the classes you like and make the rest again. The result can be
saved as a CSV file or as a calendar for your phone.

The same from the command line:

```bash
timetabler solve data/faculty -o week.csv
timetabler solve data/faculty --exact --time-limit 300 -o best.csv
timetabler check data/faculty week.csv
timetabler diagnose data/faculty
timetabler calendar data/faculty week.csv --section S1_L1 --first-day 2026-09-20 --weeks 14 -o my.ics
```

`check` works for any timetable in that CSV format, also one made by hand. `solve` checks its own
result and ends with exit code 1 if anything is missing or broken.

Your own faculty needs five CSV files like those in [data/faculty](data/faculty). Mistakes in
them are listed together, with the file and, where there is one, the line.

| File | Columns |
|---|---|
| `TimeSlots.csv` | `TimeSlotID`, `Day`, `StartTime`, `EndTime` (like `9:00 AM` or `13:30`; at most 16 slots a day, and they must not overlap) |
| `Courses.csv` | `CourseID`, `CourseName`, `Credits`, `Type` (`Lecture`, `Lab` or `Lecture and Lab`, which means two classes a week) |
| `Instructor.csv` | `InstructorID`, `Name`, `PreferredSlots` (`Any time` or, for example, `Not on Monday`), `QualifiedCourses` (course ids in one quoted list: `"MTH111, ACM215"`) |
| `Rooms.csv` | `RoomID`, `Type` (`Lecture` or `Lab`), `Capacity` |
| `Sections.csv` | `SectionID`, `StudentCount`, `Courses` (a quoted list as above) |

## How it works

1. **Search** takes a class that has no place yet, puts it where it disturbs least, and takes out
   whatever is in the way. Classes that were taken out often become harder to take out again,
   which makes it unlikely to run in circles. The idea is Tomáš Müller's iterative forward search,
   which the timetabling system UniTime is built on.
2. **Improve** is simulated annealing: a class moves to another slot, or two classes swap, and a
   worse week is accepted less and less often. No rule is ever broken on the way.
3. **Rooms** need no search. In each slot the biggest section gets the smallest room that fits. A
   teacher with two classes in a row stays in the same room if the others still fit.
4. **Exact** describes the problem to OR-Tools CP-SAT with the same points, and starts from the
   improved timetable. It finds the best timetable and proves it, or gives a lower limit, or
   proves that there is no complete timetable.
5. **Check** goes through the rules one by one. It shares no code with the four steps above.
6. **Diagnose** looks for a proof that no timetable can exist: too many classes for a section, too
   few rooms of a size, or too few teacher hours for a group of courses (maximum flow). For
   example, with 9 lecture rooms: "195 lecture lessons have 20 students or more, but the 9 lecture
   rooms with 20 seats or more offer only 180 places in 20 time slots".

## Tests

```bash
pip install -e ".[dev]"
pytest
node --test tests/page.test.mjs
```

- Every kind of mistake is planted into a good timetable, and the checker must find it.
- On small random faculties the exact solver must agree with trying every possibility.
- The saved results are computed again where that is quick, and the numbers in this README are
  compared with them.
- The last command plays the web page in a real browser (Node 22 and Chrome, Chromium or Edge).

`python experiments/run.py` makes all results again. It takes about 20 minutes, mostly for the
exact solver. `experiments/report.py` and `experiments/plots.py` turn them into tables and figures;
the plots need the extra `dev` or `plots`.

## Limitations

- All results come from one faculty. Another one may be harder.
- The points per goal are my choice. Other values give other timetables.
- Every class takes one slot a week. Labs that take two slots in a row are not possible, and
  students are only seen as whole sections.
- Teachers who have two classes in a row keep their room when that is possible, but improving the
  week does not look at this: the number of room changes went up from 68 to 84.
- When there is no complete timetable, search can leave out more classes than greedy: 18 against 15
  with 9 lecture rooms.
- The web page is made for one person on their own computer. It has no login, and it only answers
  to that computer.

## Where things are

| Folder | What |
|---|---|
| `src/timetabler` | The package: loader, checker, solvers, command line, web page |
| `experiments` | The scripts behind the results, and the original solver with its mistakes |
| `results` | CSV files, tables and figures |
| `data/faculty` | The sample. Staff names are replaced by numbers, and a few course titles by more general ones |

This began as a course project. The original solver is kept in
[experiments/original_solver.py](experiments/original_solver.py) for comparison.

## License

[MIT](LICENSE)
