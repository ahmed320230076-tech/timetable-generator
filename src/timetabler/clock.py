"""Reading a time of day, for the loader and everything that needs the clock."""

import re


def parse_time(text):
    """Minutes after midnight of "9:00 AM" or "13:30"."""
    match = re.fullmatch(r"([0-9]{1,2}):([0-9]{2})(?:\s*([AaPp])\.?[Mm]\.?)?", text.strip())
    if match:
        hour, minute, half = int(match[1]), int(match[2]), match[3]
        if minute < 60 and (1 <= hour <= 12 if half else hour < 24):
            if half:
                hour = hour % 12 + (12 if half in "Pp" else 0)
            return 60 * hour + minute
    raise ValueError(f"cannot read the time '{text}' (write it like 9:00 AM or 13:30)")
