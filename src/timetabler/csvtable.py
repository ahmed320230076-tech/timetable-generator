"""Reading a CSV text into trimmed rows that remember their line number."""

import csv
import io


def read_rows(name, text, columns, errors):
    """Return [(line, {column: value})]. Problems are added to `errors`, naming file and line."""
    source = io.StringIO(text.removeprefix("\ufeff"), newline="")
    reader = csv.reader(source, skipinitialspace=True)
    rows = []
    try:
        header = [column.strip() for column in next(reader, [])]
        if not any(header):
            errors.append(f"{name}: the file is empty")
            return []
        absent = [column for column in columns if column not in header]
        if absent:
            errors.append(f"{name}, line 1: missing column {', '.join(absent)}")
            return []
        end = reader.line_num
        for values in reader:
            line, end = end + 1, reader.line_num
            values = [value.strip() for value in values]
            if not any(values):
                continue
            if any(values[len(header) :]):
                # Usually an unquoted list; reading on would silently drop part of it.
                errors.append(f"{name}, line {line}: more values than columns (quote the lists)")
                continue
            values += [""] * (len(header) - len(values))
            rows.append((line, dict(zip(header, values))))
    except csv.Error as error:
        errors.append(f"{name}, line {reader.line_num}: {error}")
    return rows
