"""Dashboard for the annual report analyser. Run with: streamlit run app/dashboard.py"""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import theme  # noqa: E402

DATA = ROOT / "data"
FIELD_LABELS = {
    "revenue": "Revenue", "gross_profit": "Gross profit", "operating_income": "Operating income",
    "net_income": "Net income", "total_assets": "Total assets",
    "total_liabilities": "Total liabilities", "equity": "Equity", "cash": "Cash",
    "total_debt": "Total debt", "operating_cash_flow": "Operating cash flow", "capex": "Capex",
    "shares_outstanding": "Shares outstanding",
}
CAUSE_ORDER = ["missing", "wrong concept", "scale", "sign", "wrong year", "other"]
OUTCOME_NAMES = {"bhar": "12-month return minus SPY", "revenue_growth": "Next-year revenue growth"}


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name)


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


def pp(x: float, digits: int = 1) -> str:
    return f"{x * 100:+.{digits}f} pp"


def page_header(title: str, lead: str) -> None:
    st.title(title)
    st.markdown(f'<p class="ledger-caption" style="font-size:1rem">{lead}</p>',
                unsafe_allow_html=True)


def overview() -> None:
    acc, by_field = load("accuracy.csv"), load("accuracy_by_field.csv")
    extracted, universe = load("extracted.csv"), load("universe.csv")
    hits, n = int(acc["match"].sum()), len(acc)
    low, high = proportion_confint(hits, n, alpha=0.05, method="wilson")
    page_header("Overview",
                "A language model reads the financial statements in each 10-K as text. Every "
                "figure it returns is then checked against the SEC's own XBRL data.")
    cols = st.columns(4)
    cards = [("Companies", f"{universe['ticker'].nunique()}", "10 in each of 5 sectors"),
             ("Reports read", f"{len(extracted)}", "10-K filings, three years each"),
             ("Figures checked", f"{n:,}", "against SEC XBRL"),
             ("Accuracy", pct(hits / n), f"95% interval {pct(low)} to {pct(high)}")]
    for col, (label, value, note) in zip(cols, cards, strict=True):
        col.markdown(theme.card(label, value, note), unsafe_allow_html=True)

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("Accuracy by figure")
    st.markdown('<p class="ledger-caption">Share of figures within half a rounding unit or '
                '0.1% of the XBRL value. Whiskers show the 95% Wilson interval.</p>',
                unsafe_allow_html=True)
    ordered = by_field.sort_values("accuracy")
    t = theme.tokens()
    fig = go.Figure(go.Bar(
        y=[FIELD_LABELS[f] for f in ordered["field"]], x=ordered["accuracy"], orientation="h",
        marker_color=t["series"][0], width=0.5,
        error_x={"type": "data", "symmetric": False,
                 "array": ordered["ci_high"] - ordered["accuracy"],
                 "arrayminus": ordered["accuracy"] - ordered["ci_low"],
                 "color": t["ink3"], "thickness": 1.2, "width": 3},
        text=[pct(a, 0) for a in ordered["accuracy"]], textposition="inside",
        insidetextanchor="start", textfont={"color": "#FFFFFF", "size": 12},
        customdata=ordered[["correct", "n"]],
        hovertemplate="%{y}<br>%{customdata[0]} of %{customdata[1]} correct<extra></extra>"))
    fig.update_xaxes(range=[0, 1.02], tickformat=".0%")
    fig.update_layout(showlegend=False, bargap=0.45)
    st.plotly_chart(theme.style(fig, 420), width="stretch", config={"displayModeBar": False})

    st.subheader("Why figures were wrong")
    labels = load("error_labels.csv").set_index("field")
    causes = [c for c in CAUSE_ORDER if c in labels.columns]
    fig = go.Figure()
    for i, cause in enumerate(causes):
        fig.add_bar(y=[FIELD_LABELS[f] for f in labels.index], x=labels[cause], name=cause,
                    orientation="h", marker_color=t["series"][i % 6], width=0.5)
    fig.update_layout(barmode="stack", bargap=0.45)
    fig.update_xaxes(title="Wrong figures")
    st.plotly_chart(theme.style(fig, 420), width="stretch", config={"displayModeBar": False})
    st.markdown(
        '<p class="ledger-caption"><b>Missing</b> means the model returned nothing for a figure '
        'XBRL has. <b>Wrong concept</b> means it matches another XBRL tag, for example total '
        'revenue against revenue from contracts. <b>Other</b> is everything left, mostly '
        'differences in how debt or the cover-page share count is read.</p>',
        unsafe_allow_html=True)

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("The sample")
    sample = (universe.groupby("sector")["ticker"].apply(lambda s: ", ".join(sorted(s)))
              .rename("Companies").reset_index().rename(columns={"sector": "Sector"}))
    st.dataframe(sample, hide_index=True, width="stretch")
    st.markdown('<p class="ledger-caption">Drawn at random from S&P 500 members on 1 January '
                '2023, using a fixed seed. Banks and REITs are left out.</p>',
                unsafe_allow_html=True)


def status_for(row: pd.Series) -> str:
    if pd.isna(row["xbrl"]):
        return '<span class="ledger-caption">No XBRL value</span>'
    if pd.isna(row["extracted"]):
        return theme.status("critical", "Missing")
    if row["match"]:
        return theme.status("good", "Correct")
    if row["match_1pct"]:
        return theme.status("warning", "Within 1%")
    return theme.status("critical", f"Wrong ({row['label']})")


def money(value: float) -> str:
    return "" if pd.isna(value) else f"{value / 1e6:,.1f}"


def company() -> None:
    universe, extracted = load("universe.csv"), load("extracted.csv")
    truth, acc = load("xbrl_truth.csv"), load("accuracy.csv")
    panel, filings = load("panel.csv"), load("filings.csv")
    page_header("Company", "One company at a time. Extracted figures sit next to the XBRL figures.")
    names = dict(zip(universe["ticker"], universe["name"], strict=True))
    left, right = st.columns([2, 1])
    ticker = left.selectbox("Company", sorted(names), format_func=lambda t: f"{names[t]} ({t})")
    years = sorted(extracted.loc[extracted["ticker"] == ticker, "fy"])
    year = right.selectbox("Fiscal year", years, index=len(years) - 1)

    rep = extracted[(extracted["ticker"] == ticker) & (extracted["fy"] == year)].iloc[0]
    filing = filings[(filings["ticker"] == ticker) & (filings["fy"] == year)].iloc[0]
    st.markdown(f'<p class="ledger-caption">Year ended {filing["period_end"]}. Filed '
                f'{filing["filing_date"]}. Amounts in millions of US dollars, shares in '
                f'millions.</p>', unsafe_allow_html=True)

    rows = []
    for field, label in FIELD_LABELS.items():
        t = truth[(truth["accession"] == rep["accession"]) & (truth["field"] == field)]
        a = acc[(acc["ticker"] == ticker) & (acc["fy"] == year) & (acc["field"] == field)]
        xbrl = t["value"].iloc[0] if not t.empty else float("nan")
        info = a.iloc[0] if not a.empty else pd.Series(
            {"xbrl": xbrl, "extracted": rep[field], "match": False, "match_1pct": False,
             "label": ""})
        rows.append(f"<tr><td>{label}</td><td class='n'>{money(rep[field])}</td>"
                    f"<td class='n'>{money(xbrl)}</td><td>{status_for(info)}</td></tr>")
    t = theme.tokens()
    st.markdown(f"""
<style>
.ledger-table {{ width: 100%; border-collapse: collapse; font-size: 0.875rem;
  background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 6px; }}
.ledger-table th {{ text-align: left; color: {t["ink2"]}; font-weight: 500; padding: 8px 12px;
  border-bottom: 1px solid {t["line_strong"]}; background: {t["surface2"]}; }}
.ledger-table td {{ padding: 8px 12px; border-bottom: 1px solid {t["line"]}; }}
.ledger-table td.n, .ledger-table th.n {{ text-align: right;
  font-variant-numeric: tabular-nums; }}
</style>
<table class="ledger-table"><thead><tr><th>Figure</th><th class="n">Extracted</th>
<th class="n">XBRL</th><th>Check</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
""", unsafe_allow_html=True)

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("Three years from the filings")
    series = truth[(truth["ticker"] == ticker) & truth["field"].isin(["revenue", "net_income"])]
    cols = st.columns(2)
    for col, field in zip(cols, ["revenue", "net_income"], strict=True):
        part = series[series["field"] == field].sort_values("fy")
        values = part["value"] / 1e6
        fig = go.Figure(go.Bar(x=part["fy"].astype(str), y=values, width=0.4,
                               marker_color=theme.signed_colours(values.fillna(0)),
                               text=[f"{v:,.0f}" for v in values], textposition="outside",
                               textfont={"color": t["ink2"], "size": 12}))
        fig.update_layout(title=f"{FIELD_LABELS[field]} (USD million, XBRL)", showlegend=False)
        fig.update_yaxes(rangemode="tozero")
        col.plotly_chart(theme.style(fig, 300), width="stretch",
                         config={"displayModeBar": False})

    st.subheader("Tone and what followed")
    me = panel[(panel["ticker"] == ticker) & (panel["fy"] == year)].iloc[0]
    cards = [("Net tone", f"{me['net_tone']:+.2f}", f"peer-adjusted {me['tone_adj']:+.2f}"),
             ("Tone quintile", f"{int(me['quintile'])} of 5", "5 is the most positive"),
             ("12-month return vs SPY", pp(me["bhar"]), f"from {me['start']} to {me['end']}"),
             ("Next-year revenue growth", pct(me["revenue_growth"]), "from the next 10-K")]
    for col, (label, value, note) in zip(st.columns(4), cards, strict=True):
        col.markdown(theme.card(label, value, note), unsafe_allow_html=True)


def tone() -> None:
    panel, llm = load("panel.csv"), load("llm_tone.csv")
    agree = load("llm_agreement.csv").iloc[0]
    page_header("Tone", "Net tone is positive words minus negative words, as a share of both, "
                        "using the Loughran-McDonald finance word lists.")
    t = theme.tokens()
    st.subheader("Net tone by sector and year")
    sectors = sorted(panel["sector"].unique())
    fig = go.Figure()
    for i, year in enumerate(sorted(panel["fy"].unique())):
        part = panel[panel["fy"] == year]
        fig.add_scatter(x=part["net_tone"], y=part["sector"], mode="markers", name=str(year),
                        marker={"color": t["series"][i], "size": 9, "opacity": 0.9,
                                "line": {"color": t["surface"], "width": 1}},
                        text=part["ticker"], hovertemplate="%{text}<br>%{x:.2f}<extra></extra>")
    fig.update_yaxes(categoryorder="array", categoryarray=sectors[::-1])
    fig.update_xaxes(title="Net tone")
    st.plotly_chart(theme.style(fig, 380), width="stretch", config={"displayModeBar": False})
    st.markdown('<p class="ledger-caption">Industrials score lower than the rest, mostly because '
                'of litigation and restructuring language. That is why the test uses tone '
                'relative to the same sector and year.</p>', unsafe_allow_html=True)

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("Most and least positive reports")
    ranked = panel.sort_values("tone_adj")
    cols = st.columns(2)
    for col, title, part in [(cols[0], "Least positive", ranked.head(8)),
                             (cols[1], "Most positive", ranked.tail(8).iloc[::-1])]:
        col.markdown(f"**{title}**")
        col.dataframe(part[["ticker", "fy", "sector", "tone_adj"]].rename(columns={
            "ticker": "Company", "fy": "Year", "sector": "Sector", "tone_adj": "Vs peers"}),
            hide_index=True, width="stretch",
            column_config={"Vs peers": st.column_config.NumberColumn(format="%+.2f"),
                           "Year": st.column_config.NumberColumn(format="%d")})

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("Does a language model rate tone the same way?")
    fig = go.Figure(go.Scatter(
        x=llm["net_tone"], y=llm["llm_rating"], mode="markers", text=llm["ticker"],
        marker={"color": t["series"][0], "size": 10, "line": {"color": t["surface"], "width": 1}},
        hovertemplate="%{text}<br>word list %{x:.2f}<br>model rating %{y}<extra></extra>"))
    fig.update_xaxes(title="Word-list net tone")
    fig.update_yaxes(title="Model rating (-3 to +3)", dtick=1, range=[-3.5, 3.5])
    st.plotly_chart(theme.style(fig, 340), width="stretch", config={"displayModeBar": False})
    st.markdown(
        f'<p class="ledger-caption">{int(agree["n"])} reports, names and years removed before '
        f'rating. Spearman rank correlation {agree["spearman_rho"]:+.2f}, bootstrap 95% interval '
        f'{agree["ci_low"]:+.2f} to {agree["ci_high"]:+.2f}.</p>', unsafe_allow_html=True)


def findings() -> None:
    results, regs = load("results.csv"), load("regressions.csv")
    power, rank = load("power.csv"), load("rank_correlation.csv")
    page_header("Findings", "Each year, the most positive fifth of firms against the least "
                            "positive fifth, ranked against peers in the same sector.")
    t = theme.tokens()
    for outcome, title in OUTCOME_NAMES.items():
        part = results[results["outcome"] == outcome]
        diff = part["diff"].to_numpy()
        labels = [f"{name}<br><b>{d * 100:+.1f}</b>" for name, d in
                  zip(part["sample"], diff, strict=True)]
        fig = go.Figure(go.Bar(
            x=labels, y=diff * 100, width=0.4,
            marker_color=theme.signed_colours(diff),
            error_y={"type": "data", "symmetric": False,
                     "array": (part["ci_high"] - part["diff"]) * 100,
                     "arrayminus": (part["diff"] - part["ci_low"]) * 100,
                     "color": t["ink3"], "thickness": 1.2, "width": 4}))
        fig.update_layout(title=f"{title}: most positive minus least positive (pp, 95% interval)",
                          showlegend=False)
        fig.update_xaxes(type="category")
        fig.update_yaxes(zeroline=True, zerolinecolor=t["line_strong"], title="Percentage points")
        st.plotly_chart(theme.style(fig, 360), width="stretch", config={"displayModeBar": False})

    pooled = results[results["sample"] == "pooled"].set_index("outcome")
    r, g = pooled.loc["bhar"], pooled.loc["revenue_growth"]
    reg = regs[regs["measure"] == "net tone"].set_index("outcome")
    st.markdown(f"""
**What the numbers say**

- Pooled over three years, the 30 most positive reports returned {pp(r['mean_top'])} against
  SPY and the 30 least positive returned {pp(r['mean_bottom'])}. The gap is {pp(r['diff'])}
  (95% interval {pp(r['ci_low'])} to {pp(r['ci_high'])}, p = {r['p']:.2f}).
- Next-year revenue growth was {pct(g['mean_top'])} for the positive group and
  {pct(g['mean_bottom'])} for the negative group. The gap is {pp(g['diff'])}
  (95% interval {pp(g['ci_low'])} to {pp(g['ci_high'])}, p = {g['p']:.2f}).
- Using tone as a continuous score on all 150 reports, with year and sector effects and
  firm-clustered errors, one standard deviation of tone goes with
  {pp(reg.loc['bhar', 'coef'])} of return (p = {reg.loc['bhar', 'p']:.2f}) and
  {pp(reg.loc['revenue_growth', 'coef'])} of revenue growth
  (p = {reg.loc['revenue_growth', 'p']:.2f}).
""")
    mdd = power.set_index("outcome").loc["bhar", "mdd_30_vs_30"]
    st.markdown(
        f'<p class="ledger-caption">None of these gaps can be told apart from zero. The sample is '
        f'also small. With 30 firms in each group, only a gap of about {mdd * 100:.0f} percentage '
        f'points in returns would be found 80% of the time, so a real but modest effect '
        f'would go unseen.</p>', unsafe_allow_html=True)

    st.markdown('<hr class="ledger-rule">', unsafe_allow_html=True)
    st.subheader("Full test results")
    shown = results.assign(
        outcome=results["outcome"].map(OUTCOME_NAMES))[
        ["sample", "outcome", "n_top", "n_bottom", "mean_top", "mean_bottom", "diff", "ci_low",
         "ci_high", "p"]]
    st.dataframe(shown, hide_index=True, width="stretch", column_config={
        "mean_top": st.column_config.NumberColumn("Mean, positive", format="%.3f"),
        "mean_bottom": st.column_config.NumberColumn("Mean, negative", format="%.3f"),
        "diff": st.column_config.NumberColumn("Gap", format="%+.3f"),
        "ci_low": st.column_config.NumberColumn("Low", format="%+.3f"),
        "ci_high": st.column_config.NumberColumn("High", format="%+.3f"),
        "p": st.column_config.NumberColumn("p", format="%.3f"),
        "n_top": "n positive", "n_bottom": "n negative"})
    rho = rank.set_index("outcome")
    st.markdown(
        f'<p class="ledger-caption">Rank correlation of tone with return: '
        f'{rho.loc["bhar", "spearman_rho"]:+.2f} (p = {rho.loc["bhar", "p"]:.2f}). With revenue '
        f'growth: {rho.loc["revenue_growth", "spearman_rho"]:+.2f} '
        f'(p = {rho.loc["revenue_growth", "p"]:.2f}).</p>', unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(page_title="Annual report analyser", layout="wide")
    theme.register()
    st.markdown(theme.css(), unsafe_allow_html=True)
    pages = [st.Page(overview, title="Overview", url_path="overview", default=True),
             st.Page(company, title="Company", url_path="company"),
             st.Page(tone, title="Tone", url_path="tone"),
             st.Page(findings, title="Findings", url_path="findings")]
    st.navigation(pages).run()


if __name__ == "__main__":
    main()
