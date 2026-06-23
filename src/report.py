"""Build every figure, table and number used in the write-up from the CSV results.

Nothing in writeup/writeup.tex is typed by hand. Numbers arrive as LaTeX macros from
writeup/numbers.tex, and tables arrive as small .tex files in writeup/tables.
Run: python -m src.report
"""
import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib import font_manager as fm
from matplotlib import pyplot as plt

from config import DATA, FIGURES, INDEX_DATE, RAW, ROOT
from src.accuracy import balance_check_stats
from src.universe import CURRENT, HISTORY, fetch, members_on

WRITEUP = ROOT / "writeup"
TABLES = WRITEUP / "tables"
INK, INK2, INK3 = "#0F1B2D", "#4A5568", "#7B8494"
LINE, LINE_STRONG = "#E4E2DC", "#CFCCC4"
SERIES = ["#2B6CB0", "#B8801A", "#13A08C", "#C05621", "#6B5FB5", "#6F8A1F"]
BLUE, RUST = "#2B6CB0", "#C05621"
NO_DATES = {"CreationDate": None, "ModDate": None}
FIELD_LABELS = {
    "revenue": "Revenue", "gross_profit": "Gross profit", "operating_income": "Operating income",
    "net_income": "Net income", "total_assets": "Total assets",
    "total_liabilities": "Total liabilities", "equity": "Equity", "cash": "Cash",
    "total_debt": "Total debt", "operating_cash_flow": "Operating cash flow", "capex": "Capex",
    "shares_outstanding": "Shares outstanding",
}


def setup_style() -> None:
    fm.fontManager.addfont(str(ROOT / "app" / "static" / "fonts" / "Inter-Variable.ttf"))
    mpl.rcParams.update({
        "font.family": "Inter", "font.size": 8, "text.color": INK, "axes.labelcolor": INK2,
        "axes.edgecolor": LINE_STRONG, "axes.linewidth": 0.8, "axes.facecolor": "#FFFFFF",
        "figure.facecolor": "#FFFFFF", "xtick.color": INK2, "ytick.color": INK2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "grid.color": LINE, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "legend.frameon": False, "pdf.fonttype": 42, "savefig.bbox": "tight",
    })


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}"


def signed(x: float, digits: int = 1) -> str:
    return f"{x * 100:+.{digits}f}".replace("-", "$-$")


def figure_accuracy(by_field: pd.DataFrame) -> None:
    ordered = by_field.sort_values("accuracy")
    fig, ax = plt.subplots(figsize=(5.6, 3.3))
    y = np.arange(len(ordered))
    ax.barh(y, ordered["accuracy"] * 100, height=0.5, color=SERIES[0])
    ax.errorbar(ordered["accuracy"] * 100, y,
                xerr=[(ordered["accuracy"] - ordered["ci_low"]) * 100,
                      (ordered["ci_high"] - ordered["accuracy"]) * 100],
                fmt="none", ecolor=INK3, elinewidth=0.9, capsize=2)
    for yi, (acc, n) in enumerate(zip(ordered["accuracy"], ordered["n"], strict=True)):
        ax.text(1.5, yi, f"{acc * 100:.0f}%", va="center", ha="left", color="white", fontsize=7)
        ax.text(101.5, yi, f"n = {n}", va="center", ha="left", color=INK3, fontsize=7)
    ax.set_yticks(y, [FIELD_LABELS[f] for f in ordered["field"]])
    ax.set_xlim(0, 100)
    ax.set_xlabel("Figures within tolerance of the XBRL value (%), with 95% interval")
    ax.grid(axis="y", visible=False)
    fig.savefig(FIGURES / "accuracy.pdf", metadata=NO_DATES)
    plt.close(fig)


def figure_tone(panel: pd.DataFrame, llm: pd.DataFrame, agree: pd.Series) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(6.6, 2.4),
                                      gridspec_kw={"width_ratios": [1.55, 1]})
    sectors = sorted(panel["sector"].unique())[::-1]
    rng = np.random.default_rng(1)
    for i, year in enumerate(sorted(panel["fy"].unique())):
        part = panel[panel["fy"] == year]
        ypos = [sectors.index(s) + (i - 1) * 0.14 + rng.normal(0, 0.012) for s in part["sector"]]
        left.scatter(part["net_tone"], ypos, s=12, color=SERIES[i], label=str(year),
                     edgecolor="white", linewidth=0.4, zorder=3)
    left.set_yticks(range(len(sectors)), sectors)
    left.set_xlabel("Net tone of the MD&A")
    left.grid(axis="y", visible=False)
    left.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.24), fontsize=7,
                handletextpad=0.2, columnspacing=1.0)
    left.set_title("By sector and year", loc="left", fontsize=8, color=INK)

    jitter = np.random.default_rng(2).normal(0, 0.05, len(llm))
    right.scatter(llm["net_tone"], llm["llm_rating"] + jitter, s=16, color=SERIES[0],
                  edgecolor="white", linewidth=0.4, zorder=3)
    right.set_yticks(range(-3, 4))
    right.set_ylim(-3.5, 3.5)
    right.set_xlabel("Word-list net tone")
    right.set_ylabel("Model rating")
    right.set_title(f"Model against word list, n = {int(agree['n'])}", loc="left", fontsize=8,
                    color=INK)
    right.text(0.04, 0.05, f"Spearman rho = {agree['spearman_rho']:+.2f}",
               transform=right.transAxes, fontsize=7, color=INK2, va="bottom")
    fig.tight_layout(w_pad=2)
    fig.savefig(FIGURES / "tone.pdf", metadata=NO_DATES)
    plt.close(fig)


def figure_tests(results: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(5.8, 2.35))
    titles = {"bhar": "12-month return minus SPY", "revenue_growth": "Next-year revenue growth"}
    for ax, (outcome, title) in zip(axes, titles.items(), strict=True):
        part = results[results["outcome"] == outcome].reset_index(drop=True)
        x = np.arange(len(part))
        diff = part["diff"] * 100
        ax.bar(x, diff, width=0.5, color=[BLUE if d >= 0 else RUST for d in diff])
        ax.errorbar(x, diff, yerr=[diff - part["ci_low"] * 100, part["ci_high"] * 100 - diff],
                    fmt="none", ecolor=INK3, elinewidth=0.9, capsize=2.5)
        ax.axhline(0, color=LINE_STRONG, linewidth=0.8)
        ax.set_xticks(x, part["sample"])
        ax.set_title(title, loc="left", fontsize=8, color=INK)
        ax.set_ylabel("Percentage points")
        ax.grid(axis="x", visible=False)
    fig.tight_layout(w_pad=2)
    fig.savefig(FIGURES / "tests.pdf", metadata=NO_DATES)
    plt.close(fig)


def write_table(name: str, lines: list[str]) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / f"{name}.tex").write_text("\n".join(lines) + "\n")


def tex(text: str) -> str:
    return text.replace("&", r"\&").replace("%", r"\%")


def tables(universe, results) -> None:
    errors = pd.read_csv(DATA / "error_labels.csv").set_index("field")
    errors["total"] = errors.sum(axis=1)
    rows = [r"\begin{tabular}{@{}lrrrrr@{}}", r"\toprule",
            r"Figure & Missing & Wrong concept & Scale & Other & All wrong \\", r"\midrule"]
    for field, r in errors.sort_values("total", ascending=False).iterrows():
        rows.append(f"{FIELD_LABELS[field]} & {int(r.get('missing', 0))} & "
                    f"{int(r.get('wrong concept', 0))} & {int(r.get('scale', 0))} & "
                    f"{int(r.get('other', 0))} & {int(r['total'])} \\\\")
    rows += [r"\midrule",
             f"All figures & {int(errors['missing'].sum())} & {int(errors['wrong concept'].sum())}"
             f" & {int(errors['scale'].sum())} & {int(errors['other'].sum())} & "
             f"{int(errors['total'].sum())} \\\\", r"\bottomrule", r"\end{tabular}"]
    write_table("causes", rows)

    sector = universe.groupby("sector")["ticker"].apply(lambda s: ", ".join(sorted(s)))
    rows = [r"\begin{tabular}{@{}lp{9.4cm}@{}}", r"\toprule", r"Sector & Companies \\",
            r"\midrule"]
    for name, tickers in sector.items():
        rows.append(f"{tex(name)} & {{\\small {tickers}}} \\\\")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write_table("sample", rows)

    names = {"bhar": "Return minus SPY", "revenue_growth": "Revenue growth"}
    rows = [r"\begin{tabular}{@{}llrrrrr@{}}", r"\toprule",
            r"Outcome & Sample & Positive (\%) & Negative (\%) & Gap (pp) & 95\% interval & $p$ \\",
            r"\midrule"]
    for outcome in names:
        for _, r in results[results["outcome"] == outcome].iterrows():
            rows.append(
                f"{names[outcome]} & {r['sample']} & {signed(r['mean_top'])} & "
                f"{signed(r['mean_bottom'])} & {signed(r['diff'])} & "
                f"{signed(r['ci_low'])} to {signed(r['ci_high'])} & {r['p']:.2f} \\\\")
        if outcome == "bhar":
            rows.append(r"\midrule")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write_table("tests", rows)


def last_price_date() -> str:
    stamp = pd.Timestamp(pd.read_csv(RAW / "prices.csv", usecols=[0]).iloc[-1, 0])
    return f"{stamp.day} {stamp:%B %Y}"


def numbers() -> dict[str, str]:
    acc = pd.read_csv(DATA / "accuracy.csv")
    by_field = pd.read_csv(DATA / "accuracy_by_field.csv").set_index("field")
    by_sector = pd.read_csv(DATA / "accuracy_by_sector.csv").set_index("sector")
    runs = pd.read_csv(DATA / "accuracy_runs.csv")
    errors = pd.read_csv(DATA / "error_labels.csv").set_index("field")
    extracted = pd.read_csv(DATA / "extracted.csv")
    universe = pd.read_csv(DATA / "universe.csv")
    panel = pd.read_csv(DATA / "panel.csv")
    results = pd.read_csv(DATA / "results.csv")
    regs = pd.read_csv(DATA / "regressions.csv")
    power = pd.read_csv(DATA / "power.csv").set_index("outcome")
    rank = pd.read_csv(DATA / "rank_correlation.csv").set_index("outcome")
    agree = pd.read_csv(DATA / "llm_agreement.csv").iloc[0]
    sections = pd.read_csv(DATA / "sections.csv")
    cost = pd.read_csv(RAW / "cost_log.csv")["usd"].sum()
    replaced = pd.read_csv(DATA / "replacements.csv")
    log = pd.read_csv(RAW / "cost_log.csv")
    final_run = log[(log["batch"] == 1)].tail(len(extracted))
    returns = pd.read_csv(DATA / "returns.csv")
    balance = balance_check_stats(acc)
    members = set(members_on(INDEX_DATE, fetch(HISTORY)))
    current = set(pd.read_csv(pd.io.common.StringIO(fetch(CURRENT)))["Symbol"])
    from statsmodels.stats.proportion import proportion_confint

    hits, n = int(acc["match"].sum()), len(acc)
    low, high = proportion_confint(hits, n, alpha=0.05, method="wilson")
    wrong = acc[~acc["match"]]
    causes = wrong["label"].value_counts()
    pooled = results[results["sample"] == "pooled"].set_index("outcome")
    reg = regs[regs["measure"] == "net tone"].set_index("outcome")
    neg = regs[regs["measure"] == "negative share"].set_index("outcome")
    out = {
        "nCompanies": str(universe["ticker"].nunique()),
        "nReports": str(len(extracted)),
        "nFigures": f"{n:,}".replace(",", r"\,"),
        "nPossible": f"{len(extracted) * 12:,}".replace(",", r"\,"),
        "nCorrect": f"{hits:,}".replace(",", r"\,"),
        "nWrong": str(len(wrong)),
        "accAll": pct(hits / n), "accLow": pct(low), "accHigh": pct(high),
        "accOnePct": pct(acc["match_1pct"].mean()),
        "runOne": pct(runs.loc[0, "accuracy"]), "runTwo": pct(runs.loc[1, "accuracy"]),
        "runThree": pct(runs.loc[2, "accuracy"]),
        "sectorBest": by_sector["accuracy"].idxmax().replace("&", r"\&"),
        "sectorBestAcc": pct(by_sector["accuracy"].max()),
        "sectorWorst": by_sector["accuracy"].idxmin().replace("&", r"\&"),
        "sectorWorstAcc": pct(by_sector["accuracy"].min()),
        "causeOther": str(int(causes.get("other", 0))),
        "causeConcept": str(int(causes.get("wrong concept", 0))),
        "causeMissing": str(int(causes.get("missing", 0))),
        "causeScale": str(int(causes.get("scale", 0))),
        "wrongWithinOnePct": str(int(wrong["match_1pct"].sum())),
        "debtAcc": pct(by_field.loc["total_debt", "accuracy"]),
        "debtOther": str(int(errors.loc["total_debt", "other"])),
        "sharesAcc": pct(by_field.loc["shares_outstanding", "accuracy"]),
        "sharesOne": pct(by_field.loc["shares_outstanding", "within_1pct"]),
        "sharesOther": str(int(errors.loc["shares_outstanding", "other"])),
        "sharesScale": str(int(errors.loc["shares_outstanding", "scale"])),
        "revAcc": pct(by_field.loc["revenue", "accuracy"]),
        "revConcept": str(int(errors.loc["revenue", "wrong concept"])),
        "revWrong": str(int(errors.loc["revenue"].sum())),
        "grossAcc": pct(by_field.loc["gross_profit", "accuracy"]),
        "grossMissing": str(int(errors.loc["gross_profit", "missing"])),
        "grossN": str(int(by_field.loc["gross_profit", "n"])),
        "assetsAcc": pct(by_field.loc["total_assets", "accuracy"], 0),
        "equityAcc": pct(by_field.loc["equity", "accuracy"], 0),
        "mdnaMedian": f"{int(sections['mdna_words'].median()):,}".replace(",", r"\,"),
        "mdnaMin": f"{int(sections['mdna_words'].min()):,}".replace(",", r"\,"),
        "mdnaMax": f"{int(sections['mdna_words'].max()):,}".replace(",", r"\,"),
        "toneMean": f"{panel['net_tone'].mean():+.2f}".replace("-", "$-$"),
        "toneIndustrials": f"{panel.loc[panel['sector'] == 'Industrials', 'net_tone'].mean():+.2f}"
                           .replace("-", "$-$"),
        "toneMin": f"{panel['net_tone'].min():+.2f}".replace("-", "$-$"),
        "toneMax": f"{panel['net_tone'].max():+.2f}".replace("-", "$-$"),
        "bharTop": signed(pooled.loc["bhar", "mean_top"]),
        "bharBottom": signed(pooled.loc["bhar", "mean_bottom"]),
        "bharDiff": signed(pooled.loc["bhar", "diff"]),
        "bharLow": signed(pooled.loc["bhar", "ci_low"]),
        "bharHigh": signed(pooled.loc["bhar", "ci_high"]),
        "bharP": f"{pooled.loc['bhar', 'p']:.2f}",
        "growthTop": pct(pooled.loc["revenue_growth", "mean_top"]),
        "growthBottom": pct(pooled.loc["revenue_growth", "mean_bottom"]),
        "growthDiff": signed(pooled.loc["revenue_growth", "diff"]),
        "growthLow": signed(pooled.loc["revenue_growth", "ci_low"]),
        "growthHigh": signed(pooled.loc["revenue_growth", "ci_high"]),
        "growthP": f"{pooled.loc['revenue_growth', 'p']:.2f}",
        "regBhar": signed(reg.loc["bhar", "coef"], 2),
        "regBharP": f"{reg.loc['bhar', 'p']:.2f}",
        "regBharNeg": signed(neg.loc["bhar", "coef"], 2),
        "regBharNegP": f"{neg.loc['bhar', 'p']:.2f}",
        "regGrowthNeg": signed(neg.loc["revenue_growth", "coef"], 2),
        "regGrowthNegP": f"{neg.loc['revenue_growth', 'p']:.2f}",
        "regGrowth": signed(reg.loc["revenue_growth", "coef"], 2),
        "regGrowthP": f"{reg.loc['revenue_growth', 'p']:.2f}",
        "bharSd": pct(power.loc["bhar", "sd"], 0),
        "mddBhar": pct(power.loc["bhar", "mdd_30_vs_30"], 0),
        "mddGrowth": pct(power.loc["revenue_growth", "mdd_30_vs_30"], 0),
        "rankBhar": f"{rank.loc['bhar', 'spearman_rho']:+.2f}".replace("-", "$-$"),
        "rankGrowth": f"{rank.loc['revenue_growth', 'spearman_rho']:+.2f}".replace("-", "$-$"),
        "llmN": str(int(agree["n"])),
        "llmRho": f"{agree['spearman_rho']:+.2f}".replace("-", "$-$"),
        "llmLow": f"{agree['ci_low']:+.2f}".replace("-", "$-$"),
        "llmHigh": f"{agree['ci_high']:+.2f}".replace("-", "$-$"),
        "llmP": f"{agree['p']:.2f}",
        "llmSpend": f"{cost:.2f}",
        "nReplaced": str(len(replaced)),
        "nUnchecked": str(len(extracted) * 12 - n),
        "tokensIn": f"{int(final_run['input_tokens'].mean()):,}".replace(",", r"\,"),
        "costRun": f"{final_run['usd'].sum():.2f}",
        "nMembers": str(len(members)),
        "nLeft": str(len(members - current)),
        "nFlagged": str(balance["flagged"]),
        "nBalanceWrong": str(balance["reports_with_wrong_balance_figure"]),
        "nFlaggedClean": str(balance["flagged_but_all_correct"]),
        "bharMean": signed(returns["bhar"].mean()),
        "bharShare": pct((returns["bhar"] < 0).mean(), 0),
        "lastPrice": last_price_date(),
        "nNeg": str(int((panel["net_tone"] < 0).sum())),
        "negShare": pct((panel["net_tone"] < 0).mean(), 0),
        "nPanel": str(len(panel)),
    }
    for year in (2022, 2023, 2024):
        row = results[(results["sample"] == str(year)) & (results["outcome"] == "bhar")].iloc[0]
        word = {2022: "Twenty", 2023: "Twentythree", 2024: "Twentyfour"}[year]
        out[f"bharDiff{word}"] = signed(row["diff"])
    return out


def write_numbers(values: dict[str, str]) -> None:
    lines = ["% Generated by src/report.py. Do not edit."]
    lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in values.items()]
    (WRITEUP / "numbers.tex").write_text("\n".join(lines) + "\n")


def write_cost_summary() -> None:
    """The dashboard shows the total model cost, but the raw log is not committed."""
    log = pd.read_csv(RAW / "cost_log.csv")
    pd.DataFrame([{"total_usd": round(log["usd"].sum(), 2), "requests": len(log)}]).to_csv(
        DATA / "cost_summary.csv", index=False)


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    setup_style()
    by_field = pd.read_csv(DATA / "accuracy_by_field.csv")
    panel = pd.read_csv(DATA / "panel.csv")
    results = pd.read_csv(DATA / "results.csv")
    universe = pd.read_csv(DATA / "universe.csv")
    llm = pd.read_csv(DATA / "llm_tone.csv")
    agree = pd.read_csv(DATA / "llm_agreement.csv").iloc[0]
    figure_accuracy(by_field)
    figure_tone(panel, llm, agree)
    figure_tests(results)
    tables(universe, results)
    write_numbers(numbers())
    write_cost_summary()
    print("figures, tables and numbers written")


if __name__ == "__main__":
    main()
