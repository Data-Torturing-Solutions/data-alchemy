"""Generic helpers for statistical spreadsheets: find the header, un-merge headers, unpivot.

Official tables put a title and notes above the header, merge header cells across columns,
spread a header over two rows, and encode two dimensions in one header
(``"Number of offences: 2016"`` / ``"Rate per 100,000: 2016 [note 10]"``). These helpers turn
such a sheet into long (tidy) records: one row per (row labels, column label, value).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable

import openpyxl

from alchemy.albedo.units import Value, clean_label, notes_in, parse_value


def open_workbook(path: str | Path):
    return openpyxl.load_workbook(path, data_only=True, read_only=False)


def read_sheet(path: str | Path | Any, sheet: str, *, fill_merged: bool = True) -> list[list[Any]]:
    """All cell values of a sheet as a list of rows. Merged ranges are filled with the
    top-left value so every column under a merged header carries the header.
    ``path`` may be an already opened workbook (see :func:`open_workbook`)."""
    wb = path if hasattr(path, "sheetnames") else open_workbook(path)
    names = {n.strip(): n for n in wb.sheetnames}
    ws = wb[names.get(sheet.strip(), sheet)]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    if fill_merged:
        for rng in ws.merged_cells.ranges:
            v = ws.cell(rng.min_row, rng.min_col).value
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    if r - 1 < len(rows) and c - 1 < len(rows[r - 1]):
                        rows[r - 1][c - 1] = v
    return rows


def sheet_names(path: str | Path) -> list[str]:
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def find_header_row(rows: list[list[Any]], first_cell: Callable[[str], bool] | None = None,
                    min_filled: int = 3) -> int:
    """Index of the header row: the first row whose first cell satisfies ``first_cell`` (if
    given) or else the first row with >= ``min_filled`` text cells that is followed by a row
    containing at least one number."""
    for i, row in enumerate(rows):
        cells = [c for c in row if c not in (None, "")]
        if first_cell is not None:
            if row and row[0] is not None and first_cell(clean_label(row[0])):
                return i
            continue
        texts = [c for c in cells if isinstance(c, str)]
        if len(texts) >= min_filled and len(texts) == len(cells) and i + 1 < len(rows):
            if any(isinstance(c, (int, float)) and not isinstance(c, bool) for c in rows[i + 1]):
                return i
    raise ValueError("header row not found")


def combine_headers(header_rows: list[list[Any]]) -> list[str]:
    """Combine a multi-row header into one label per column. Blank cells in upper rows inherit
    from the left (a merged/spanning group header); labels are joined with ' | '."""
    width = max(len(r) for r in header_rows)
    filled: list[list[str]] = []
    for r_i, row in enumerate(header_rows):
        cur, out = "", []
        for c in range(width):
            v = row[c] if c < len(row) else None
            if v not in (None, ""):
                cur = clean_label(v)
                out.append(cur)
            else:
                # only spanning group headers (not the last row) are forward-filled
                out.append(cur if r_i < len(header_rows) - 1 else "")
        filled.append(out)
    labels = []
    for c in range(width):
        parts = []
        for row in filled:
            if row[c] and row[c] not in parts:
                parts.append(row[c])
        labels.append(" | ".join(parts))
    return labels


def unpivot(rows: list[list[Any]], header_row: int, n_id_cols: int, *, header_rows: int = 1,
            stop: Callable[[list[Any]], bool] | None = None,
            skip: Callable[[list[Any]], bool] | None = None,
            parse: Callable[[object], Value] = parse_value) -> Iterable[dict[str, Any]]:
    """Yield long records from a wide table.

    Each record: ``{"row": [id values...], "column": label, "notes": [...], "raw": cell,
    "value": float|None, "marker": str|None, "unit": str|None, "row_index": i}``.
    Row-label cells keep their original text (callers clean them; we expose ``clean_label``).
    """
    hdr_raw = rows[header_row:header_row + header_rows]
    labels = combine_headers(hdr_raw)
    raw_labels = [" ".join(str(r[c]) for r in hdr_raw if c < len(r) and r[c] is not None)
                  for c in range(len(labels))]
    for i in range(header_row + header_rows, len(rows)):
        row = rows[i]
        if not any(c not in (None, "") for c in row):
            continue
        if stop and stop(row):
            break
        if skip and skip(row):
            continue
        ids = list(row[:n_id_cols])
        for c in range(n_id_cols, len(labels)):
            if not labels[c]:
                continue
            raw = row[c] if c < len(row) else None
            v = parse(raw)
            yield {"row": ids, "column": labels[c], "notes": notes_in(raw_labels[c]), "raw": raw,
                   "value": v.value, "marker": v.marker, "unit": v.unit, "row_index": i}
