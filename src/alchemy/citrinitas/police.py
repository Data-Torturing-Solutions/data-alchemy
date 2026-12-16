"""Deduplicate police.uk street-level crimes.

We ask data.police.uk for crimes inside each neighbourhood polygon. Neighbourhood polygons can
overlap or share edges, and a split polygon (over the 10k cap) is fetched as quadrants, so the
same crime can be returned by more than one call. The crime ``id`` is stable within a month, so:

* rows with the same ``crime_id`` are the **same crime** (exact duplicate -> keep one);
* rows sharing a non-empty ``persistent_id`` with different ``crime_id`` in the same month are
  flagged as **possible duplicates** but kept: police.uk can publish several street-level rows
  for one crime reference (e.g. several offences / locations), and the ONS counts offences, so
  collapsing them would be a guess. We report how much they would change the totals.
"""

from __future__ import annotations

from typing import Any

import duckdb


def dedupe(con: duckdb.DuckDBPyConnection, landed_parquet: str) -> dict[str, Any]:
    """Create table ``police_crimes`` (one row per crime_id) in ``con`` and return stats."""
    con.execute(f"""
        create or replace table police_crimes_landed as select * from read_parquet('{landed_parquet}');
        create or replace table police_crimes as
        with ranked as (
          select *,
                 count(*) over (partition by crime_id) as n_landed,
                 list(neighbourhood) over (partition by crime_id) as landed_in,
                 row_number() over (partition by crime_id order by has_location desc, source_file) as rn
          from police_crimes_landed
        ), one as (select * exclude (rn) from ranked where rn = 1)
        select one.*,
               case when persistent_id is not null
                    then count(*) over (partition by persistent_id, month) end as persistent_id_rows
        from one
    """)
    s = con.execute("""
        select (select count(*) from police_crimes_landed),
               count(*),
               count(*) filter (where n_landed > 1),
               (select count(*) from police_crimes_landed) - count(*),
               count(*) filter (where persistent_id_rows > 1),
               count(distinct (persistent_id, month)) filter (where persistent_id_rows > 1),
               count(*) filter (where not has_location)
        from police_crimes
    """).fetchone()
    return {
        "landed_rows": s[0], "unique_crimes": s[1], "crimes_seen_in_more_than_one_call": s[2],
        "duplicate_rows_removed": s[3], "rows_sharing_persistent_id_same_month": s[4],
        "persistent_id_groups": s[5],
        "rows_if_persistent_id_groups_collapsed": s[1] - s[4] + s[5],
        "no_location_crimes": s[6],
    }
