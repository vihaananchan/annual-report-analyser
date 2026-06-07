"""Compare extracted figures with the XBRL figures and score them.

Tolerance rule: a figure is correct when it is within half of the last digit the filing
prints, or within 0.1% of the XBRL value, whichever is larger. The 0.1% floor stops a
figure rounded in a table from failing on a technicality. A second, looser count at 1%
is reported next to it.
"""
from decimal import Decimal

import pandas as pd

from config import DATA
from src.extract import FIELDS, SCALE

REL_TOL = 0.001
LOOSE_TOL = 0.01


def display_unit(value: float, scale: str) -> float:
    """Size of the last printed digit in dollars, e.g. 0.1 million for '20,094.2' in millions."""
    shown = Decimal(str(round(value / SCALE[scale], 6))).normalize()
    decimals = max(0, -shown.as_tuple().exponent)
    return SCALE[scale] / 10 ** decimals


def within_tolerance(value: float, truth: float, unit: float) -> bool:
    return abs(value - truth) <= max(unit / 2, REL_TOL * abs(truth))


def within_loose(value: float, truth: float) -> bool:
    return abs(value - truth) <= LOOSE_TOL * abs(truth)


def compare() -> pd.DataFrame:
    """One row per extracted figure that has an XBRL figure to check against."""
    extracted = pd.read_csv(DATA / "extracted.csv")
    truth = pd.read_csv(DATA / "xbrl_truth.csv")
    rows = []
    for _, rep in extracted.iterrows():
        for field in FIELDS:
            t = truth[(truth["accession"] == rep["accession"]) & (truth["field"] == field)]
            if t.empty or pd.isna(t.iloc[0]["value"]):
                continue
            truth_value = float(t.iloc[0]["value"])
            value = rep[field]
            exact = loose = False
            if pd.notna(value):
                unit = display_unit(value, rep[f"{field}_scale"])
                exact = within_tolerance(value, truth_value, unit)
                loose = within_loose(value, truth_value)
            rows.append({"ticker": rep["ticker"], "fy": rep["fy"], "field": field,
                         "extracted": value, "xbrl": truth_value, "match": exact,
                         "match_1pct": loose})
    return pd.DataFrame(rows)


def main() -> None:
    result = compare()
    print(f"{len(result)} figures checked, {result['match'].mean():.1%} within tolerance, "
          f"{result['match_1pct'].mean():.1%} within 1%")
    print(result.groupby("field")[["match", "match_1pct"]].mean().round(2).to_string())
    print(result[~result["match"]].to_string(index=False))


if __name__ == "__main__":
    main()
