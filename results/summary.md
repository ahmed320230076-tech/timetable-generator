# Results

Made by `experiments/report.py` from the CSV files in this folder.

## Who places every class

| solver | days off | missing classes | given to an unqualified person | broken rules | runs with nothing missing |
| --- | --- | --- | --- | --- | --- |
| original | kept | 103 (103 to 105) | 20 | 123 (123 to 125) | 0 of 20 |
| original, names trimmed | kept | 1 (0 to 3) | 0 | 1 (0 to 3) | 2 of 20 |
| greedy | kept | 0 (0 to 2) | 0 | 0 (0 to 2) | 15 of 20 |
| greedy | ignored | 0 | 0 | 0 | 20 of 20 |
| search | kept | 0 | 0 | 0 | 20 of 20 |
| search | ignored | 0 | 0 | 0 | 20 of 20 |

## Fewer lecture rooms

| lecture rooms | missing, greedy | missing, search |
| --- | --- | --- |
| 14 | 0 (0 to 1) | 0 |
| 13 | 0 (0 to 1) | 0 |
| 12 | 0 (0 to 1) | 0 |
| 11 | 0 (0 to 1) | 0 |
| 10 | 3 (2 to 5) | 0 |
| 9 | 15 (15 to 16) | 18 (16 to 19) |

With 9 lecture rooms diagnose says: 195 lecture lessons have 20 students or more, but the 9 lecture rooms with 20 seats or more offer only 180 places in 20 time slots.

## How comfortable the week is

| method | runs | missing | gaps | first or last slot | over the share | on a day off | room changes | points |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| search | 10 | 0 | 71.5 (57 to 77) | 169.5 (164 to 180) | 41.5 (34 to 48) | 0 | 68 (63 to 85) | 457.5 (437 to 495) |
| improve, 200,000 steps | 10 | 0 | 0 | 70.5 (66 to 73) | 0 | 0 | 83 (71 to 95) | 70.5 (66 to 73) |
| improve, 2,000,000 steps | 10 | 0 | 0 | 63 (61 to 64) | 0 | 0 | 84 (77 to 98) | 63 (61 to 64) |
| exact | 1 | 0 | 0 | 55 | 0 | 0 | - | 55 |

Proven: no complete timetable has fewer than 55 points.

Room changes are not given for the exact timetable: they cost no points, so they differ between runs of the solver.

## What a lecture room is worth

| lecture rooms | rooms limit | people limit | improve, 200,000 steps | exact | lower bound | proven |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | 95 | 46 | 101 (99 to 105) | 95 | 95 | yes |
| 11 | 85 | 46 | 91 (89 to 93) | 85 | 85 | yes |
| 12 | 75 | 46 | 83 (82 to 87) | 75 | 75 | yes |
| 13 | 65 | 46 | 76.5 (73 to 80) | 65 | 65 | yes |
| 14 | 55 | 46 | 70.5 (66 to 73) | 55 | 55 | yes |
| 15 | 45 | 46 | 67 (65 to 71) | 46 | 46 | yes |
| 16 | 35 | 46 | 63 (59 to 69) | 46 | 46 | yes |
| 17 | 25 | 46 | 63.5 (59 to 69) | 46 | 46 | yes |
| 18 | 15 | 46 | 61.5 (59 to 67) | 46 | 46 | yes |
| 19 | 5 | 46 | 63 (59 to 65) | 46 | 46 | yes |
| 20 | 0 | 46 | 61 (58 to 63) | 46 | 46 | yes |

The people who are short: 60 classes of PHY113, ECE111, LRA106, PHY123 for Teacher 04, Teacher 06, Teacher 07, Teacher 49 (32 free middle slots);
12 classes of LRA101 for Teacher 05 (8 free middle slots);
12 classes of LRA103 for Teacher 33 (8 free middle slots);
20 classes of CSE423 for Teacher 13, Teacher 54 (16 free middle slots);
18 classes of ACM215 for Teacher 03, Teacher 55 (16 free middle slots);
18 classes of CNC111 for Teacher 20, Teacher 43 (16 free middle slots);
18 classes of MTH212 for Teacher 21, Teacher 56 (16 free middle slots).

## One more person where the people are the limit

| people | lecture rooms | rooms limit | people limit | improve, 200,000 steps | exact | lower bound | proven |
| --- | --- | --- | --- | --- | --- | --- | --- |
| as it is | 15 | 45 | 46 | 67 (65 to 71) | 46 | 46 | yes |
| one more like Teacher 04 | 15 | 45 | 38 | 61.5 (57 to 67) | 45 | 45 | yes |

## One person absent

| a complete timetable without this person | proof by | people |
| --- | --- | --- |
| possible | search | 42 |
| impossible | diagnose | 14 |

| absent | answer | why |
| --- | --- | --- |
| Teacher 03 | impossible | ACM215: 18 lessons a week, but only Teacher 55 can teach them, with 16 free slots together |
| Teacher 04 | impossible | PHY113, PHY123: 32 lessons a week, but only Teacher 49 can teach them, with 16 free slots together |
| Teacher 05 | impossible | LRA101: 12 lessons a week, but nobody can teach them |
| Teacher 06 | impossible | PHY113, ECE111, LRA106, PHY123: 60 lessons a week, but only Teacher 04, Teacher 07, Teacher 49 can teach them, with 48 free slots together |
| Teacher 07 | impossible | PHY113, ECE111, LRA106, PHY123: 60 lessons a week, but only Teacher 04, Teacher 06, Teacher 49 can teach them, with 48 free slots together |
| Teacher 13 | impossible | CSE423: 20 lessons a week, but only Teacher 54 can teach them, with 16 free slots together |
| Teacher 20 | impossible | CNC111: 18 lessons a week, but only Teacher 43 can teach them, with 16 free slots together |
| Teacher 21 | impossible | MTH212: 18 lessons a week, but only Teacher 56 can teach them, with 16 free slots together |
| Teacher 33 | impossible | LRA103: 12 lessons a week, but nobody can teach them |
| Teacher 43 | impossible | CNC111: 18 lessons a week, but only Teacher 20 can teach them, with 16 free slots together |
| Teacher 49 | impossible | PHY113, PHY123: 32 lessons a week, but only Teacher 04 can teach them, with 16 free slots together |
| Teacher 54 | impossible | CSE423: 20 lessons a week, but only Teacher 13 can teach them, with 16 free slots together |
| Teacher 55 | impossible | ACM215: 18 lessons a week, but only Teacher 03 can teach them, with 16 free slots together |
| Teacher 56 | impossible | MTH212: 18 lessons a week, but only Teacher 21 can teach them, with 16 free slots together |

## What a word means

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
