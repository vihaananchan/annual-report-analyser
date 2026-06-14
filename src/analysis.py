"""Does a more positive MD&A go with better returns or faster revenue growth?

Each year the 50 firms are ranked on sector-demeaned net tone. The top and bottom
quintiles (10 firms each, 30 each when the three years are pooled) are compared with a
Welch t-test, which does not assume equal variances. A regression on all 150 reports uses
tone as a continuous variable, with year and sector dummies and standard errors clustered by
firm, because the same firm appears in three years.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from config import DATA

OUTCOMES = {"bhar": "12-month return minus SPY", "revenue_growth": "next-year revenue growth"}


def load_panel() -> pd.DataFrame:
    tone = pd.read_csv(DATA / "tone.csv")
    returns = pd.read_csv(DATA / "returns.csv")[["ticker", "fy", "start", "end", "bhar"]]
    growth = pd.read_csv(DATA / "growth.csv")[["ticker", "fy", "revenue_growth"]]
    panel = tone.merge(returns, on=["ticker", "fy"]).merge(growth, on=["ticker", "fy"])
    panel["tone_z"] = (panel["tone_adj"] - panel["tone_adj"].mean()) / panel["tone_adj"].std()
    panel["neg_adj"] = panel["negative_share"] - panel.groupby(["sector", "fy"])[
        "negative_share"].transform("mean")
    panel["neg_z"] = (panel["neg_adj"] - panel["neg_adj"].mean()) / panel["neg_adj"].std()
    return panel


def welch(top: pd.Series, bottom: pd.Series) -> dict:
    """Difference in means (top minus bottom) with a 95% interval from Welch's method."""
    top, bottom = top.dropna(), bottom.dropna()
    var_t, var_b = top.var(ddof=1) / len(top), bottom.var(ddof=1) / len(bottom)
    se = np.sqrt(var_t + var_b)
    df = (var_t + var_b) ** 2 / (var_t**2 / (len(top) - 1) + var_b**2 / (len(bottom) - 1))
    diff = top.mean() - bottom.mean()
    half = stats.t.ppf(0.975, df) * se
    t_stat, p_value = stats.ttest_ind(top, bottom, equal_var=False)
    return {"n_top": len(top), "n_bottom": len(bottom), "mean_top": top.mean(),
            "mean_bottom": bottom.mean(), "diff": diff, "ci_low": diff - half,
            "ci_high": diff + half, "t": t_stat, "p": p_value}


def quintile_tests(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    groups = [(str(year), panel[panel["fy"] == year]) for year in sorted(panel["fy"].unique())]
    groups.append(("pooled", panel))
    for label, part in groups:
        for outcome in OUTCOMES:
            result = welch(part.loc[part["quintile"] == 5, outcome],
                           part.loc[part["quintile"] == 1, outcome])
            rows.append({"sample": label, "outcome": outcome, **result})
    return pd.DataFrame(rows)


def regressions(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    groups = pd.factorize(panel["ticker"])[0]
    for outcome in OUTCOMES:
        for label, term in [("net tone", "tone_z"), ("negative share", "neg_z")]:
            data = panel.dropna(subset=[outcome])
            model = smf.ols(f"{outcome} ~ {term} + C(fy) + C(sector)", data=data).fit(
                cov_type="cluster", cov_kwds={"groups": groups[data.index]})
            low, high = model.conf_int().loc[term]
            rows.append({"outcome": outcome, "measure": label, "coef": model.params[term],
                         "se": model.bse[term], "ci_low": low, "ci_high": high,
                         "p": model.pvalues[term], "n": int(model.nobs),
                         "r2": model.rsquared})
    return pd.DataFrame(rows)


def rank_correlation(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for outcome in OUTCOMES:
        rho, p = stats.spearmanr(panel["tone_adj"], panel[outcome])
        rows.append({"outcome": outcome, "spearman_rho": rho, "p": p, "n": len(panel)})
    return pd.DataFrame(rows)


def minimum_detectable_difference(sd: float, n_per_group: int, alpha=0.05, power=0.8) -> float:
    """Smallest true difference in means that a two-sample test finds with the stated power."""
    df = 2 * n_per_group - 2
    return float((stats.t.ppf(1 - alpha / 2, df) + stats.t.ppf(power, df))
                 * sd * np.sqrt(2 / n_per_group))


def power_table(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for outcome in OUTCOMES:
        sd = panel[outcome].std()
        rows.append({"outcome": outcome, "sd": sd,
                     "mdd_30_vs_30": minimum_detectable_difference(sd, 30),
                     "mdd_10_vs_10": minimum_detectable_difference(sd, 10)})
    return pd.DataFrame(rows)


def main() -> None:
    panel = load_panel()
    panel.round(5).to_csv(DATA / "panel.csv", index=False)
    tests = quintile_tests(panel)
    tests.round(5).to_csv(DATA / "results.csv", index=False)
    regressions(panel).round(5).to_csv(DATA / "regressions.csv", index=False)
    rank_correlation(panel).round(5).to_csv(DATA / "rank_correlation.csv", index=False)
    power_table(panel).round(5).to_csv(DATA / "power.csv", index=False)
    pd.set_option("display.width", 200)
    print(tests.round(3).to_string(index=False))
    print(regressions(panel).round(3).to_string(index=False))
    print(rank_correlation(panel).round(3).to_string(index=False))
    print(power_table(panel).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
