"""Apache Iceberg on a laptop: pyiceberg ``SqlCatalog`` backed by SQLite, files on local disk.

* catalog:   ``data/warehouse/catalog.db`` (SQLite)
* warehouse: ``data/warehouse/`` (Parquet data files + Iceberg metadata JSON / Avro manifests)
* namespace: ``alchemy``

Every pipeline run overwrites each gold table, which creates a new Iceberg **snapshot**; older
snapshots stay readable (time travel) until expired.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa

NAMESPACE = "alchemy"


def catalog(warehouse: Path):
    from pyiceberg.catalog.sql import SqlCatalog

    warehouse.mkdir(parents=True, exist_ok=True)
    cat = SqlCatalog(
        "alchemy",
        uri=f"sqlite:///{warehouse / 'catalog.db'}",
        # a plain absolute path, not a file:// URI: pyiceberg turns file:///C:/... into /C:/... on Windows
        warehouse=warehouse.resolve().as_posix(),
    )
    if (NAMESPACE,) not in cat.list_namespaces():
        cat.create_namespace(NAMESPACE)
    return cat


def _iceberg_friendly(t: pa.Table) -> pa.Table:
    """Iceberg (format v2) has no unsigned / large / dictionary / null types: normalise the Arrow schema."""
    fields = []
    for f in t.schema:
        typ = f.type
        if pa.types.is_large_string(typ) or pa.types.is_string_view(typ):
            typ = pa.string()
        elif pa.types.is_large_list(typ):
            typ = pa.list_(pa.string()) if pa.types.is_large_string(typ.value_type) else pa.list_(typ.value_type)
        elif pa.types.is_list(typ) and (pa.types.is_large_string(typ.value_type) or pa.types.is_string_view(typ.value_type)):
            typ = pa.list_(pa.string())
        elif pa.types.is_unsigned_integer(typ):
            typ = pa.int64()
        elif pa.types.is_decimal(typ):
            typ = pa.float64()
        elif pa.types.is_dictionary(typ):
            typ = typ.value_type
        elif pa.types.is_null(typ):        # an all-NULL column (format v2 has no null type)
            typ = pa.string()
        fields.append(pa.field(f.name, typ, nullable=True))
    return t.cast(pa.schema(fields))


def write(cat, name: str, table: pa.Table, run_label: str, extra_props: dict[str, str] | None = None) -> dict[str, Any]:
    """Create or overwrite ``alchemy.<name>``; returns the new snapshot's id and summary.

    Snapshot properties: ``alchemy.run`` (the run label) plus ``extra_props`` (e.g. ``alchemy.threshold``,
    the Citrinitas link threshold that produced this version)."""
    from pyiceberg.exceptions import NoSuchTableError

    data = _iceberg_friendly(table)
    ident = f"{NAMESPACE}.{name}"
    try:
        tbl = cat.load_table(ident)
        if tbl.schema().as_arrow() != data.schema:
            with tbl.update_schema(allow_incompatible_changes=True) as upd:
                upd.union_by_name(data.schema)
            tbl = cat.load_table(ident)
        tbl.overwrite(data, snapshot_properties={"alchemy.run": run_label, **(extra_props or {})})
    except NoSuchTableError:
        tbl = cat.create_table(ident, schema=data.schema)
        tbl.append(data, snapshot_properties={"alchemy.run": run_label, **(extra_props or {})})
    tbl = cat.load_table(ident)
    snap = tbl.current_snapshot()
    return {"table": ident, "rows": data.num_rows, "snapshot_id": snap.snapshot_id if snap else None,
            "snapshots": len(tbl.snapshots()), "metadata_location": tbl.metadata_location}


def history(cat, name: str) -> list[dict[str, Any]]:
    """Snapshots of ``alchemy.<name>`` (oldest first) with row counts from the snapshot summary."""
    tbl = cat.load_table(f"{NAMESPACE}.{name}")
    out = []
    for s in tbl.snapshots():
        summ = s.summary.additional_properties if s.summary else {}
        out.append({
            "snapshot_id": s.snapshot_id,
            "committed_at": datetime.fromtimestamp(s.timestamp_ms / 1000, tz=timezone.utc).isoformat(),
            "operation": s.summary.operation.value if s.summary else None,
            "total_records": int(summ.get("total-records", 0)),
            "run": summ.get("alchemy.run"),
            "threshold": summ.get("alchemy.threshold"),
        })
    return out


def read_snapshot(cat, name: str, snapshot_id: int | None = None) -> pa.Table:
    tbl = cat.load_table(f"{NAMESPACE}.{name}")
    return tbl.scan(snapshot_id=snapshot_id).to_arrow()


def duckdb_scan_sql(metadata_location: str, version: int | None = None) -> str:
    loc = metadata_location.removeprefix("file://")
    return f"iceberg_scan('{loc}')"


def duckdb_read(con, metadata_location: str) -> tuple[str, int]:
    """Count rows of an Iceberg table with DuckDB's iceberg extension.
    Returns (engine, rows); raises if the extension is unavailable."""
    con.execute("load iceberg").fetchall()
    n = con.execute(f"select count(*) from {duckdb_scan_sql(metadata_location)}").fetchone()[0]
    return "duckdb-iceberg", n
