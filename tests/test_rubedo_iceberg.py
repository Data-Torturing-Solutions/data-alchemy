"""Iceberg via a pyiceberg SqlCatalog (sqlite): two runs -> two snapshots -> time travel."""

import duckdb
import pyarrow as pa
import pytest

from alchemy.rubedo import iceberg


def test_two_runs_time_travel(tmp_path):
    cat = iceberg.catalog(tmp_path / "warehouse")
    run1 = pa.table({"company_number": ["01820911", "13832480", "04049890"], "establishments": [1, 1, 2]})
    run2 = pa.table({"company_number": ["01820911", "13832480"], "establishments": [1, 3]})
    w1 = iceberg.write(cat, "mart_test", run1, "run-1")
    w2 = iceberg.write(cat, "mart_test", run2, "run-2")
    assert w1["rows"] == 3 and w2["rows"] == 2
    hist = iceberg.history(cat, "mart_test")
    runs = [h["run"] for h in hist]
    assert runs[0] == "run-1" and runs[-1] == "run-2"
    first, last = hist[0]["snapshot_id"], hist[-1]["snapshot_id"]
    assert iceberg.read_snapshot(cat, "mart_test", first).num_rows == 3
    assert iceberg.read_snapshot(cat, "mart_test").num_rows == 2
    assert hist[-1]["total_records"] == 2

    # DuckDB reads the same table through its iceberg extension (if installed; offline-safe skip)
    con = duckdb.connect()
    try:
        con.execute("load iceberg").fetchall()
    except duckdb.Error:
        pytest.skip("duckdb iceberg extension not installed (run `make setup` online once)")
    engine, n = iceberg.duckdb_read(con, w2["metadata_location"])
    assert (engine, n) == ("duckdb-iceberg", 2)
    loc = w2["metadata_location"].removeprefix("file://")
    old = con.execute(f"select count(*) from iceberg_scan('{loc}', snapshot_from_id={first})").fetchone()[0]
    assert old == 3


def test_iceberg_friendly_types(tmp_path):
    cat = iceberg.catalog(tmp_path / "wh")
    t = pa.table({"n": pa.array([1, 2], pa.int64()), "d": pa.array([None, None], pa.null()),
                  "s": pa.array(["a", None], pa.large_string())})
    assert iceberg.write(cat, "odd", t, "r")["rows"] == 2
