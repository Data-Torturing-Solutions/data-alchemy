"""Precision / recall of the FSA -> Companies House links against hand-labelled pairs.

The labels live in ``tests/fixtures/link_labels.csv`` (columns ``fhrsid, company_number, label``
plus the record text the labeller saw). ``label`` is ``same``, ``different`` or ``unsure``.

Read the numbers with their sampling in mind:

* Labelled pairs were drawn **from the candidate table** (pairs that survived blocking and scored
  p >= 0.001) and **stratified towards high matcher scores**. Plain recall on that sample is recall
  on a score-stratified sample, not the share of all true links the pipeline finds.
  :func:`band_estimate` re-weights each probability band by its population in the candidate table.
* True links lost by blocking (or below p = 0.001) can never appear in this sample, so neither
  estimate measures blocking recall.
* ``unsure`` labels are excluded from precision/recall but counted: ``predicted_unsure`` says how
  many accepted links a human could not confirm, and ``precision_unsure_as_wrong`` is the
  pessimistic end of the precision range.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

LABELS = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "link_labels.csv"

# Thresholds reported in the sweep (deliberately includes values below the chosen 0.5).
SWEEP_THRESHOLDS = (0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 0.9, 0.95, 0.99)
# Matcher-probability bands for the population-weighted estimate: [lo, hi).
BANDS = ((0.0, 0.01), (0.01, 0.1), (0.1, 0.5), (0.5, 0.9), (0.9, 1.0000001))


def load_labels(path: Path = LABELS, include_unsure: bool = False) -> list[dict[str, str]]:
    if not path.exists():
        return []
    keep = ("same", "different", "unsure") if include_unsure else ("same", "different")
    with open(path, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r.get("label") in keep]


def _key(r: dict[str, str]) -> tuple[str, str]:
    return (str(r["fhrsid"]), str(r["company_number"]))


def metrics(labels: list[dict[str, str]], predicted: set[tuple[str, str]]) -> dict[str, Any]:
    """Confusion counts on ``same``/``different`` labels; ``unsure`` rows are counted separately."""
    tp = fp = fn = tn = 0
    unsure = predicted_unsure = 0
    errors = []
    for r in labels:
        key = _key(r)
        pos = key in predicted
        if r["label"] == "unsure":
            unsure += 1
            predicted_unsure += pos
            continue
        same = r["label"] == "same"
        if pos and same:
            tp += 1
        elif pos and not same:
            fp += 1
            errors.append({"type": "false_positive", **{k: r[k] for k in ("fhrsid", "company_number")}})
        elif same:
            fn += 1
            errors.append({"type": "false_negative", **{k: r[k] for k in ("fhrsid", "company_number")}})
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (2 * precision * recall / (precision + recall)) if precision and recall else None
    low = tp / (tp + fp + predicted_unsure) if tp + fp + predicted_unsure else None
    return {"labelled_pairs": tp + fp + fn + tn, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "positives": tp + fn, "predicted_links": tp + fp,
            "unsure": unsure, "predicted_unsure": predicted_unsure,
            "precision": precision, "precision_unsure_as_wrong": low,
            "recall": recall, "f1": f1, "errors": errors}


def predicted_at(scored: dict[tuple[str, str], float], best: dict[str, str], t: float) -> set[tuple[str, str]]:
    return {(f, c) for (f, c), p in scored.items() if p >= t and best.get(f) == c}


def band_estimate(labels: list[dict[str, str]], scored: dict[tuple[str, str], float],
                  predicted: set[tuple[str, str]], bands: Iterable[tuple[float, float]] = BANDS) -> dict[str, Any]:
    """Population-weighted precision/recall over the candidate table.

    Within each matcher-probability band, the labelled pairs' share of ``same`` (and of ``same``
    and predicted) is scaled up to the number of candidate pairs in that band. ``unsure`` labels
    are left out. This corrects for the score-stratified labelling; it cannot see true links that
    blocking never produced.
    """
    lab = {_key(r): r["label"] for r in labels if r["label"] in ("same", "different")}
    rows, est_pos, est_tp, est_pred, est_pred_same = [], 0.0, 0.0, 0.0, 0.0
    complete = True
    for lo, hi in bands:
        keys = [k for k, p in scored.items() if lo <= p < hi]
        pop = len(keys)
        pop_pred = sum(k in predicted for k in keys)
        s = sum(lab.get(k) == "same" for k in keys)
        d = sum(lab.get(k) == "different" for k in keys)
        tp = sum(lab.get(k) == "same" and k in predicted for k in keys)
        fp = sum(lab.get(k) == "different" and k in predicted for k in keys)
        row = {"band": f"{lo:g}-{min(hi, 1.0):g}", "population": pop, "predicted": pop_pred,
               "labelled_same": s, "labelled_different": d, "tp": tp, "fp": fp}
        if s + d:
            est_pos += pop * s / (s + d)
            est_tp += pop * tp / (s + d)
        elif pop:
            complete = False
        if pop_pred:
            if tp + fp:
                est_pred += pop_pred
                est_pred_same += pop_pred * tp / (tp + fp)
            else:
                complete = False
        rows.append(row)
    return {"bands": rows,
            "estimated_true_pairs": round(est_pos, 1), "estimated_true_pairs_found": round(est_tp, 1),
            "weighted_recall": est_tp / est_pos if est_pos else None,
            "weighted_precision": est_pred_same / est_pred if est_pred else None,
            "every_band_labelled": complete,
            "note": "labelled pairs re-weighted by candidate-table population per matcher-probability band; "
                    "unsure excluded; does not measure true links lost by blocking"}


def sweep(labels: list[dict[str, str]], scored: dict[tuple[str, str], float],
          best: dict[str, str], thresholds=SWEEP_THRESHOLDS,
          weight_labels: list[dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """Precision/recall if we had used other thresholds (same best-per-establishment rule).

    With ``weight_labels`` each row also carries the population-weighted estimate from
    :func:`band_estimate` computed on those labels (use all splits: bands are thin).
    """
    out = []
    for t in thresholds:
        pred = predicted_at(scored, best, t)
        m = metrics(labels, pred)
        m.pop("errors")
        row = {"threshold": t, **m}
        if weight_labels is not None:
            be = band_estimate(weight_labels, scored, pred)
            row["weighted_recall"] = be["weighted_recall"]
            row["weighted_precision"] = be["weighted_precision"]
        out.append(row)
    return out
