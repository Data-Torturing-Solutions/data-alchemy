"""Statistical cells, suppression markers and the generic wide-to-long xlsx helper."""

import openpyxl
import pytest

from alchemy.albedo import xlsx
from alchemy.albedo.units import area_key, clean_label, notes_in, parse_value


@pytest.mark.parametrize("raw, value, marker, unit", [
    (46919, 46919.0, None, None),
    ("1,234", 1234.0, None, None),
    ("[u]", None, "u", None),            # ONS: unreliable
    ("u", None, "u", None),              # MoJ Table 4 rate column
    ("[x]", None, "x", None),
    ("[z]", None, "z", None),
    ("+", None, "+", None),              # ONS Table P3, City of London: undocumented marker
    ("-6.9%", -6.9, None, "percent"),
    ("123 [r]", 123.0, None, None),      # revised
    ("(12)", -12.0, None, None),
    (None, None, None, None),
])
def test_parse_value(raw, value, marker, unit):
    v = parse_value(raw)
    assert (v.value, v.marker, v.unit) == (value, marker, unit)


def test_parse_value_rejects_text():
    with pytest.raises(ValueError):
        parse_value("Dorset")


def test_labels_and_area_keys():
    raw = "Total recorded crime\n (excluding fraud) \n[note 2]"   # ONS P1 header, verbatim
    assert clean_label(raw) == "Total recorded crime (excluding fraud)"
    assert notes_in("Rate [note 1, 2]") == [1, 2]
    assert area_key("Devon & Cornwall") == area_key("Devon and Cornwall") == area_key("devon-and-cornwall")
    assert area_key("ENGLAND AND WALES [note 3]") == "england and wales"


def _merged_workbook(path):
    """A sheet with a two-row merged header, laid out like a GSS table."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Table_1"
    ws.append(["Table 1: offences [note 1]"])
    ws.append([])
    ws.append(["Area", "Number of offences", None, "Rate per 100,000 [note 2]", None])
    ws.append([None, 2025, 2026, 2025, 2026])
    ws.append(["Dorset", 216, "227", "u", 31])
    ws.append(["England and Wales", "18,667", 19000, 31, "[x]"])
    ws.append(["Source: MoJ"])
    ws.merge_cells("B3:C3")
    ws.merge_cells("D3:E3")
    ws.merge_cells("A3:A4")
    wb.save(path)


def test_unpivot_merged_header(tmp_path):
    p = tmp_path / "t.xlsx"
    _merged_workbook(p)
    rows = xlsx.read_sheet(p, "Table_1")
    assert rows[3][0] == "Area"            # merged A3:A4 filled down
    h = xlsx.find_header_row(rows, lambda s: s.lower() == "area")
    assert h == 2
    out = list(xlsx.unpivot(rows, h, 1, header_rows=2, stop=lambda r: str(r[0]).startswith("Source")))
    assert len(out) == 8
    by = {(r["row"][0], r["column"]): r for r in out}
    assert by[("Dorset", "Number of offences | 2026")]["value"] == 227.0
    assert by[("Dorset", "Rate per 100,000 | 2025")]["marker"] == "u"
    assert by[("Dorset", "Rate per 100,000 | 2025")]["notes"] == [2]
    assert by[("England and Wales", "Number of offences | 2025")]["value"] == 18667.0
    assert by[("England and Wales", "Rate per 100,000 | 2026")]["marker"] == "x"


def test_combine_headers_forward_fills_groups_only():
    assert xlsx.combine_headers([["A", "Group", None], [None, "x", "y"]]) == ["A", "Group | x", "Group | y"]


def test_real_ons_table_p1(ungz):
    """ONS PFA tables (snapshot): Dorset total recorded crime excluding fraud, year ending June 2026."""
    path = ungz("ons_prc/*/pfatables*.xlsx.gz")
    rows = xlsx.read_sheet(path, "Table P1")
    h = xlsx.find_header_row(rows, lambda s: s.lower().startswith("area code"))
    recs = [r for r in xlsx.unpivot(rows, h, 2) if r["row"][0] == "E23000039"]
    total = next(r for r in recs if r["column"] == "Total recorded crime (excluding fraud)")
    assert total["value"] == 46919.0
    assert total["notes"]                      # the header carries a [note n] reference


def test_real_moj_table_4(ungz):
    """MoJ knife and offensive weapon sentencing (snapshot): headers are 'Number of offences: 2016'..."""
    path = ungz("moj/*/*Knife*.xlsx.gz")
    rows = xlsx.read_sheet(path, "Table_4")
    h = xlsx.find_header_row(rows, lambda s: s.lower().startswith("police force area"))
    recs = {r["column"]: r for r in xlsx.unpivot(rows, h, 1) if r["row"][0] == "Dorset"}
    assert recs["Number of offences: 2026"]["value"] == 227.0
    rates = [k for k in recs if k.lower().startswith("rate")]
    assert len(rates) == 11
