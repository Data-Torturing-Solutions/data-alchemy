"""Link FSA food establishments to Companies House companies: no shared identifier.

Pipeline (all inside one DuckDB connection):

1. **Prepare.** Each FSA establishment can carry several candidate legal names (whole name,
   either side of "trading as", a bracketed "(Care South Ltd)", the part before " - " ...;
   see ``albedo.names.candidate_legal_names``). We explode them into one row per candidate.
2. **Block.** Only compare pairs that share (a) the full postcode, or (b) the exact normalised
   name anywhere in the area (registered office is often an accountant, not the shop), or
   (c) the postcode sector + first name token.
3. **Score** with Splink (Fellegi-Sunter) on DuckDB. ``u`` probabilities are estimated from the
   data by random sampling; ``m`` probabilities are set from documented judgement (below) rather
   than EM, because EM on a sparse one-to-many link dominated by mass-registration addresses
   (e.g. formation agents with hundreds of companies at one postcode) converges to nonsense.
   Postcode agreement gets a term-frequency adjustment so agreeing on a formation agent's
   postcode is weak evidence while agreeing on a quiet street is strong.
4. **Reduce.** Keep the best candidate name per (establishment, company), then the best
   company per establishment (ties -> ambiguous, not linked).
"""

from __future__ import annotations

import logging
from typing import Any

import duckdb

STOP = "('THE','AND','OF')"

# m-probabilities: P(level | true match). Judgement, documented here and in docs/CONTRACT.md.
M_NAME = {"exact": 0.58, "nospace": 0.05, "contained": 0.12, "one_word": 0.04, "edit": 0.06, "jaccard": 0.07,
          "else": 0.08}
M_POSTCODE = {"exact": 0.45, "sector": 0.12, "district": 0.08, "else": 0.35}
M_HOUSE = {"exact": 0.60, "else": 0.40}
PRIOR_RULE_RECALL = 0.2


def prepare(con: duckdb.DuckDBPyConnection, fsa_parquet: str, ch_parquet: str) -> None:
    con.execute(f"""
        create or replace table link_fsa as
        select fhrsid::varchar || '#' || i::varchar as unique_id, fhrsid::varchar as record_id,
               cand as name,
               list_filter(list_distinct(string_split(cand, ' ')), lambda x: x not in {STOP}) as name_tokens,
               string_split(cand, ' ')[1] as first_token,
               postcode, postcode_sector, postcode_district, house_number
        from (select *, unnest(name_candidates) as cand, generate_subscripts(name_candidates, 1) as i
              from read_parquet('{fsa_parquet}'))
        where cand <> '';
        create or replace table link_ch as
        select company_number as unique_id, company_number as record_id, name_norm as name,
               name_tokens, name_tokens[1] as first_token,
               postcode, postcode_sector, postcode_district, house_number
        from read_parquet('{ch_parquet}') where name_norm <> '';
    """)


def _settings():
    from splink import SettingsCreator, block_on
    import splink.comparison_library as cl
    import splink.comparison_level_library as cll

    nos = "replace({c}_l,' ','')", "replace({c}_r,' ','')"
    l_ns, r_ns = (x.format(c="name") for x in nos)
    shared = "len(list_intersect(name_tokens_l, name_tokens_r))"
    name = cl.CustomComparison(output_column_name="name", comparison_levels=[
        cll.NullLevel("name"),
        cll.ExactMatchLevel("name").configure(m_probability=M_NAME["exact"]),
        cll.CustomLevel(f"{l_ns} = {r_ns}", "name equal ignoring spaces")
           .configure(m_probability=M_NAME["nospace"]),
        cll.CustomLevel(f"{shared} >= 2 and {shared} = least(len(name_tokens_l), len(name_tokens_r))",
                        "all tokens of the shorter name in the longer (>= 2 tokens)")
           .configure(m_probability=M_NAME["contained"]),
        cll.CustomLevel(f"least(len(name_tokens_l), len(name_tokens_r)) = 1 and {shared} = 1 "
                        f"and length(list_intersect(name_tokens_l, name_tokens_r)[1]) >= 6",
                        "one-word name contained in the other (word >= 6 letters)")
           .configure(m_probability=M_NAME["one_word"]),
        cll.CustomLevel(f"1 - levenshtein({l_ns}, {r_ns})::double / greatest(length({l_ns}), length({r_ns})) >= 0.85",
                        "name edit similarity >= 0.85")
           .configure(m_probability=M_NAME["edit"]),
        cll.CustomLevel(f"{shared}::double / len(list_distinct(list_concat(name_tokens_l, name_tokens_r))) >= 0.5",
                        "name token Jaccard >= 0.5")
           .configure(m_probability=M_NAME["jaccard"]),
        cll.ElseLevel().configure(m_probability=M_NAME["else"]),
    ])
    postcode = cl.CustomComparison(output_column_name="postcode", comparison_levels=[
        cll.NullLevel("postcode"),
        cll.ExactMatchLevel("postcode").configure(m_probability=M_POSTCODE["exact"],
                                                  tf_adjustment_column="postcode", tf_adjustment_weight=1.0),
        cll.ExactMatchLevel("postcode_sector").configure(m_probability=M_POSTCODE["sector"]),
        cll.ExactMatchLevel("postcode_district").configure(m_probability=M_POSTCODE["district"]),
        cll.ElseLevel().configure(m_probability=M_POSTCODE["else"]),
    ])
    house = cl.CustomComparison(output_column_name="house_number", comparison_levels=[
        cll.NullLevel("house_number"),
        cll.ExactMatchLevel("house_number").configure(m_probability=M_HOUSE["exact"]),
        cll.ElseLevel().configure(m_probability=M_HOUSE["else"]),
    ])
    return SettingsCreator(
        link_type="link_only", unique_id_column_name="unique_id",
        comparisons=[name, postcode, house],
        blocking_rules_to_generate_predictions=[
            block_on("postcode"), block_on("name"), block_on("postcode_sector", "first_token")],
        retain_intermediate_calculation_columns=True, additional_columns_to_retain=["record_id"],
    ), block_on


NAME_REASON = ["name differs", "name token Jaccard >= 0.5", "name edit similarity >= 0.85",
               "one-word name contained in the other", "shorter name contained in longer", "name equal ignoring spaces", "name exact"]
POSTCODE_REASON = ["postcode differs", "same postcode district", "same postcode sector", "same postcode"]


def score(con: duckdb.DuckDBPyConnection, *, u_max_pairs: float = 2e6, seed: int = 42,
          min_probability: float = 0.001) -> dict[str, Any]:
    """Score candidate pairs; creates table ``link_scored`` (one row per establishment x company)."""
    from splink import Linker
    from splink.backends.duckdb import DuckDBAPI

    settings, block_on = _settings()
    db = DuckDBAPI(con)
    left = db.register("link_fsa", dataset_display_name="fsa")
    right = db.register("link_ch", dataset_display_name="companies_house")
    linker = Linker([left, right], settings, log_level=logging.ERROR)
    # Prior: pairs agreeing on exact name AND postcode, divided by that rule's recall. On the dev
    # labels only ~13% of true links satisfy it (registered office is usually an accountant's
    # address, not the premises); we assume 0.2.
    linker.training.estimate_probability_two_random_records_match(
        [block_on("name", "postcode")], recall=PRIOR_RULE_RECALL)
    linker.training.estimate_u_using_random_sampling(max_pairs=u_max_pairs, seed=seed)
    linker.table_management.compute_tf_table("postcode")
    pred = linker.inference.predict(threshold_match_probability=min_probability)
    con.register("_pred", pred.as_duckdbpyrelation())
    # orient: left = fsa, right = companies_house (Splink orders by source name)
    con.execute("""
        create or replace table link_pairs as
        select case when source_dataset_l = 'fsa' then record_id_l else record_id_r end as fhrsid,
               case when source_dataset_l = 'fsa' then record_id_r else record_id_l end as company_number,
               case when source_dataset_l = 'fsa' then name_l else name_r end as fsa_name_candidate,
               case when source_dataset_l = 'fsa' then name_r else name_l end as ch_name_norm,
               match_probability, match_weight, gamma_name, gamma_postcode, gamma_house_number
        from _pred;
        create or replace table link_scored as
        select * from (
          select *, row_number() over (partition by fhrsid, company_number
                                       order by match_weight desc) as rn from link_pairs) where rn = 1;
        alter table link_scored drop column rn;
    """)
    con.unregister("_pred")
    params = {}
    for c in linker._settings_obj.comparisons:
        params[c.output_column_name] = [
            {"level": lv.label_for_charts, "m": lv.m_probability, "u": lv.u_probability}
            for lv in c.comparison_levels if not lv.is_null_level]
    lam = linker._settings_obj._probability_two_random_records_match
    n = con.execute("select count(*) from link_scored").fetchone()[0]
    return {"probability_two_random_records_match": lam, "scored_pairs": n, "parameters": params}


def reason(gamma_name: int | None, gamma_postcode: int | None, gamma_house: int | None) -> str:
    parts = []
    if gamma_name is not None and gamma_name >= 0:
        parts.append(NAME_REASON[gamma_name])
    else:
        parts.append("name missing")
    if gamma_postcode is not None and gamma_postcode >= 0:
        parts.append(POSTCODE_REASON[gamma_postcode])
    else:
        parts.append("postcode missing")
    if gamma_house == 1:
        parts.append("same house number")
    elif gamma_house == 0:
        parts.append("house number differs")
    return "; ".join(parts)


def _reason_sql() -> str:
    """SQL twin of :func:`reason` (kept in sync by a test)."""
    n = " ".join(f"when {i} then '{t}'" for i, t in enumerate(NAME_REASON))
    p = " ".join(f"when {i} then '{t}'" for i, t in enumerate(POSTCODE_REASON))
    return (f"concat_ws('; ', case gamma_name {n} else 'name missing' end, "
            f"case gamma_postcode {p} else 'postcode missing' end, "
            "case gamma_house_number when 1 then 'same house number' when 0 then 'house number differs' end)")


def select_links(con: duckdb.DuckDBPyConnection, threshold: float) -> dict[str, Any]:
    """Best company per establishment above ``threshold`` -> table ``links`` (+ reasons)."""
    con.execute(f"""
        create or replace table link_best as
        select *, count(*) over (partition by fhrsid, match_weight) as ties,
               row_number() over (partition by fhrsid order by match_weight desc, company_number) as rk
        from link_scored where match_probability >= {threshold};
        create or replace table links as
        select fhrsid, company_number, match_probability, match_weight,
               {_reason_sql()} as match_reason
        from link_best where rk = 1 and ties = 1;
    """)
    s = con.execute(f"""select count(*), count(distinct company_number),
        (select count(distinct fhrsid) from link_best where rk = 1 and ties > 1)
        from links""").fetchone()
    return {"threshold": threshold, "links": s[0], "companies_linked": s[1], "ambiguous_establishments": s[2]}
