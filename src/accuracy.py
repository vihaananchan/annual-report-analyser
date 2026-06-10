"""Compare extracted figures with the XBRL figures and score them.

Tolerance rule: a figure is correct when it is within half of the last digit the filing
prints, or within 0.1% of the XBRL value, whichever is larger. The 0.1% floor stops a
figure rounded in a table from failing on a technicality. A second, looser count at 1%
is reported next to it.
"""
from decimal import Decimal

import pandas as pd
from statsmodels.stats.proportion import proportion_confint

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


def parse_alternatives(text) -> list[float]:
    if not isinstance(text, str) or not text:
        return []
    return [float(item.split("=")[1]) for item in text.split(";")]


def error_label(value, truth, prior, alternatives, unit) -> str:
    """Why a figure is wrong. The first rule that fits wins."""
    if pd.isna(value):
        return "missing"
    if truth != 0 and value != 0:
        ratio = abs(value / truth)
        for power in (3, 6, 9):
            for factor in (10**power, 10**-power):
                if abs(ratio / factor - 1) <= 0.01:
                    return "scale"
    if within_tolerance(-value, truth, unit) and value != 0:
        return "sign"
    if pd.notna(prior) and within_tolerance(value, prior, unit):
        return "wrong year"
    if any(within_tolerance(value, alt, unit) for alt in alternatives):
        return "wrong concept"
    return "other"


def compare() -> pd.DataFrame:
    """One row per extracted figure that has an XBRL figure to check against."""
    extracted = pd.read_csv(DATA / "extracted.csv")
    truth = pd.read_csv(DATA / "xbrl_truth.csv")
    filings = pd.read_csv(DATA / "filings.csv")[["accession", "sector"]]
    extracted = extracted.merge(filings, on="accession")
    truth = truth.set_index(["accession", "field"])
    rows = []
    for _, rep in extracted.iterrows():
        for field in FIELDS:
            key = (rep["accession"], field)
            if key not in truth.index or pd.isna(truth.loc[key, "value"]):
                continue
            t = truth.loc[key]
            truth_value = float(t["value"])
            value = rep[field]
            unit = display_unit(value, rep[f"{field}_scale"]) if pd.notna(value) else 1.0
            exact = pd.notna(value) and within_tolerance(value, truth_value, unit)
            loose = pd.notna(value) and within_loose(value, truth_value)
            label = "correct" if exact else error_label(
                value, truth_value, t["prior_value"], parse_alternatives(t["alternatives"]), unit)
            rows.append({"ticker": rep["ticker"], "sector": rep["sector"], "fy": rep["fy"],
                         "field": field, "extracted": value, "xbrl": truth_value,
                         "xbrl_tag": t["tag"], "xbrl_kind": t["kind"],
                         "match": bool(exact), "match_1pct": bool(loose), "label": label})
    return pd.DataFrame(rows)


def wilson(successes: int, n: int) -> tuple[float, float]:
    low, high = proportion_confint(successes, n, alpha=0.05, method="wilson")
    return float(low), float(high)


def summarise(result: pd.DataFrame, by: str) -> pd.DataFrame:
    rows = []
    for key, group in result.groupby(by):
        n, hits = len(group), int(group["match"].sum())
        low, high = wilson(hits, n)
        rows.append({by: key, "n": n, "correct": hits, "accuracy": hits / n,
                     "ci_low": low, "ci_high": high, "within_1pct": group["match_1pct"].mean()})
    return pd.DataFrame(rows)


def balance_check_stats(result: pd.DataFrame) -> dict:
    """How well the assets = liabilities + equity check flags reports with wrong figures."""
    extracted = pd.read_csv(DATA / "extracted.csv")
    bs = result[result["field"].isin(["total_assets", "total_liabilities", "equity"])]
    wrong = bs[~bs["match"]].groupby(["ticker", "fy"]).size().rename("wrong").reset_index()
    merged = extracted[["ticker", "fy", "balance_ok"]].merge(wrong, on=["ticker", "fy"], how="left")
    merged["has_wrong"] = merged["wrong"].fillna(0) > 0
    flagged = ~merged["balance_ok"]
    return {
        "reports": len(merged),
        "flagged": int(flagged.sum()),
        "reports_with_wrong_balance_figure": int(merged["has_wrong"].sum()),
        "wrong_and_flagged": int((merged["has_wrong"] & flagged).sum()),
        "flagged_but_all_correct": int((flagged & ~merged["has_wrong"]).sum()),
    }


def main() -> None:
    result = compare()
    result.to_csv(DATA / "accuracy.csv", index=False)
    by_field = summarise(result, "field").sort_values("accuracy", ascending=False)
    by_field.round(4).to_csv(DATA / "accuracy_by_field.csv", index=False)
    summarise(result, "sector").round(4).to_csv(DATA / "accuracy_by_sector.csv", index=False)
    summarise(result, "fy").round(4).to_csv(DATA / "accuracy_by_year.csv", index=False)
    errors = result[~result["match"]].groupby(["field", "label"]).size().unstack(fill_value=0)
    errors.to_csv(DATA / "error_labels.csv")
    n, hits = len(result), int(result["match"].sum())
    low, high = wilson(hits, n)
    print(f"{n} figures, {hits} correct = {hits / n:.1%} (95% CI {low:.1%} to {high:.1%}), "
          f"{result['match_1pct'].mean():.1%} within 1%")
    print(by_field.round(3).to_string(index=False))
    print(errors.to_string())
    print(balance_check_stats(result))


if __name__ == "__main__":
    main()
