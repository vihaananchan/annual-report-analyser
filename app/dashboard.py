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
CAUSE_ORDER = ["missing", "wrong concept", "scale", "other"]
CHART_HEIGHT = 360
NO_BAR = {"displayModeBar": False}
MINUS = "−"


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name)


def num(x: float, digits: int = 1) -> str:
    return f"{x:,.{digits}f}".replace("-", MINUS)


def signed(x: float, digits: int = 1) -> str:
    return f"{x:+,.{digits}f}".replace("-", MINUS)


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


def pp(x: float, digits: int = 1) -> str:
    return signed(x * 100, digits)


def day(text: str) -> str:
    stamp = pd.Timestamp(text)
    return f"{stamp.day} {stamp:%b %Y}"


def top(title: str, lead: str) -> None:
    st.markdown(theme.header("Annual report analyser", title, lead), unsafe_allow_html=True)


def card_chart(key: str, title: str, caption: str, fig: go.Figure, height: int = CHART_HEIGHT):
    with st.container(border=True, key=f"card_{key}"):
        st.markdown(theme.card_title(title, caption), unsafe_allow_html=True)
        st.plotly_chart(theme.style(fig, height), width="stretch", config=NO_BAR, theme=None)


def overview() -> None:
    acc, by_field = load("accuracy.csv"), load("accuracy_by_field.csv")
    extracted, universe = load("extracted.csv"), load("universe.csv")
    cost = load("cost_summary.csv").iloc[0]
    hits, n = int(acc["match"].sum()), len(acc)
    low, high = proportion_confint(hits, n, alpha=0.05, method="wilson")
    top("Overview",
        "This project tests how far a language model can be trusted to read annual reports. It "
        "pulled twelve figures out of 150 10-K filings, and every one was checked against the "
        "SEC's own XBRL data. The same reports were then used to ask whether a more upbeat "
        "tone goes with better results.")

    tiles = [("Accuracy", pct(hits / n), f"{hits:,} of {n:,} figures correct"),
             ("Reports read", f"{len(extracted)}", "10-K filings, three years each"),
             ("Companies", f"{universe['ticker'].nunique()}", "ten from each of five sectors"),
             ("Model cost", f"${cost['total_usd']:.2f}", "all runs together, Claude Haiku 4.5")]
    for col, (label, value, note) in zip(st.columns(4), tiles, strict=True):
        col.markdown(theme.tile(label, value, note), unsafe_allow_html=True)
    st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)

    t = theme.tokens()
    ordered = by_field.sort_values("accuracy")
    fig = go.Figure(go.Bar(
        y=[FIELD_LABELS[f] for f in ordered["field"]], x=ordered["accuracy"], orientation="h",
        marker_color=t["series"][0], width=0.55,
        error_x={"type": "data", "symmetric": False,
                 "array": ordered["ci_high"] - ordered["accuracy"],
                 "arrayminus": ordered["accuracy"] - ordered["ci_low"],
                 "color": t["ink3"], "thickness": 1.2, "width": 3},
        text=[pct(a, 0) for a in ordered["accuracy"]], textposition="inside",
        insidetextanchor="start", textfont={"color": "#FFFFFF", "size": 12},
        customdata=ordered[["correct", "n"]],
        hovertemplate="%{y}<br>%{customdata[0]} of %{customdata[1]} correct<extra></extra>"))
    fig.update_xaxes(range=[0, 1.02], tickformat=".0%", title="Share of figures that matched",
                     showgrid=True)
    fig.update_layout(showlegend=False)
    card_chart("accuracy", "How often each figure was right",
               "A figure counts as right when it is within half of the last digit the report "
               "prints, or within 0.1% of the XBRL value. The lines are 95% intervals (overall "
               f"{pct(low)} to {pct(high)}). They are wide where few figures could be checked.", fig, 420)

    labels = load("error_labels.csv").set_index("field")
    labels = labels.loc[labels.sum(axis=1).sort_values().index]
    fig = go.Figure()
    for i, cause in enumerate(c for c in CAUSE_ORDER if c in labels.columns):
        fig.add_bar(y=[FIELD_LABELS[f] for f in labels.index], x=labels[cause], name=cause,
                    orientation="h", marker_color=t["series"][i], width=0.55,
                    hovertemplate="%{y}<br>" + cause + ": %{x}<extra></extra>")
    fig.update_layout(barmode="stack", legend_traceorder="normal")
    fig.update_xaxes(title="Wrong figures", showgrid=True)
    card_chart("errors", "Why the wrong ones were wrong",
               "Most of these are not misreadings. The model and the XBRL data often define a "
               "figure differently, which lands in 'other' for debt and share counts. 'Missing' "
               "means the model gave nothing where XBRL has a value. 'Wrong concept' means it "
               "matches a different XBRL tag in the same filing.", fig, 400)

    rows = [[sector, ", ".join(sorted(g["ticker"]))]
            for sector, g in universe.groupby("sector")]
    with st.container(border=True, key="card_sample"):
        st.markdown(theme.card_title(
            "The sample", "Ten companies per sector were drawn at random from S&P 500 members on "
                          "1 January 2023, with a fixed seed. Banks and REITs were left out because "
                          "their statements look different."), unsafe_allow_html=True)
        st.markdown(theme.table(["Sector", "Companies"], rows), unsafe_allow_html=True)


def status_for(row: pd.Series) -> str:
    if pd.isna(row["xbrl"]):
        return '<span class="m">No XBRL value</span>'
    if pd.isna(row["extracted"]):
        return theme.status("critical", "Missing")
    if row["match"]:
        return theme.status("good", "Correct")
    if row["match_1pct"]:
        return theme.status("warning", "Within 1%")
    return theme.status("critical", f"Wrong ({row['label']})")


def money(value: float) -> str:
    return '<span class="m">none</span>' if pd.isna(value) else num(value / 1e6, 1)


def company() -> None:
    universe, extracted = load("universe.csv"), load("extracted.csv")
    truth, acc = load("xbrl_truth.csv"), load("accuracy.csv")
    panel, filings = load("panel.csv"), load("filings.csv")
    top("Company",
        "Pick a company and a year to see what the model read next to what the SEC data says. "
        "Each figure is marked as correct, close or wrong.")
    names = dict(zip(universe["ticker"], universe["name"], strict=True))
    with st.container(border=True, key="card_pick"):
        left, right = st.columns([2, 1])
        ticker = left.selectbox("Company", sorted(names),
                                format_func=lambda t: f"{names[t]} ({t})")
        years = sorted(extracted.loc[extracted["ticker"] == ticker, "fy"])
        year = right.selectbox("Fiscal year", years, index=len(years) - 1)

    rep = extracted[(extracted["ticker"] == ticker) & (extracted["fy"] == year)].iloc[0]
    filing = filings[(filings["ticker"] == ticker) & (filings["fy"] == year)].iloc[0]
    rows = []
    for field, label in FIELD_LABELS.items():
        t = truth[(truth["accession"] == rep["accession"]) & (truth["field"] == field)]
        a = acc[(acc["ticker"] == ticker) & (acc["fy"] == year) & (acc["field"] == field)]
        xbrl = t["value"].iloc[0] if not t.empty else float("nan")
        info = a.iloc[0] if not a.empty else pd.Series(
            {"xbrl": xbrl, "extracted": rep[field], "match": False, "match_1pct": False,
             "label": ""})
        rows.append([label, money(rep[field]), money(xbrl), status_for(info)])
    with st.container(border=True, key="card_table"):
        st.markdown(theme.card_title(
            "What the model read, and what XBRL says",
            f"Year ended {day(filing['period_end'])}, filed {day(filing['filing_date'])}. "
            f"Amounts in millions of US dollars, shares in millions."), unsafe_allow_html=True)
        st.markdown(theme.table(["Figure", "Extracted", "XBRL", "Check"], rows, {1, 2}),
                    unsafe_allow_html=True)

    series = truth[(truth["ticker"] == ticker) & truth["field"].isin(["revenue", "net_income"])]
    cols = st.columns(2)
    t = theme.tokens()
    for col, field in zip(cols, ["revenue", "net_income"], strict=True):
        part = series[series["field"] == field].sort_values("fy")
        values = part["value"] / 1e6
        fig = go.Figure(go.Bar(
            x=part["fy"].astype(str), y=values, width=0.4,
            marker_color=theme.signed_colours(values.fillna(0)),
            text=[num(v, 0) for v in values], textposition="outside", cliponaxis=False,
            textfont={"color": t["ink2"], "size": 12},
            hovertemplate="%{x}<br>%{y:,.0f} million<extra></extra>"))
        fig.update_layout(showlegend=False)
        fig.update_xaxes(type="category")
        fig.update_yaxes(title="USD million", rangemode="tozero", tickformat=",")
        with col:
            card_chart(field, FIELD_LABELS[field], "From the XBRL data.", fig, 300)

    me = panel[(panel["ticker"] == ticker) & (panel["fy"] == year)].iloc[0]
    st.markdown("<div class='lg-eyebrow' style='margin:8px 0 12px'>Tone and what followed</div>",
                unsafe_allow_html=True)
    tiles = [("Net tone", signed(me["net_tone"], 2), f"{signed(me['tone_adj'], 2)} against peers"),
             ("Tone quintile", f"{int(me['quintile'])} of 5", "5 is the most positive"),
             ("12-month return vs SPY", f"{pp(me['bhar'])} pp",
              f"{day(me['start'])} to {day(me['end'])}"),
             ("Next-year revenue growth", pct(me["revenue_growth"]), "from the next 10-K")]
    for col, (label, value, note) in zip(st.columns(4), tiles, strict=True):
        col.markdown(theme.tile(label, value, note), unsafe_allow_html=True)


def tone() -> None:
    panel, llm = load("panel.csv"), load("llm_tone.csv")
    agree = load("llm_agreement.csv").iloc[0]
    negative = int((panel["net_tone"] < 0).sum())
    top("Tone",
        "Tone here is the share of positive against negative words in the management "
        "discussion, using the Loughran and McDonald finance word lists. Most reports "
        f"({negative / len(panel):.0%}, {negative} of {len(panel)}) come out negative, because "
        "finance writing leans that way. Each firm is therefore compared with others in the "
        "same sector and year.")
    t = theme.tokens()
    sectors = sorted(panel["sector"].unique())
    fig = go.Figure()
    for i, year in enumerate(sorted(panel["fy"].unique())):
        part = panel[panel["fy"] == year]
        fig.add_scatter(x=part["net_tone"], y=part["sector"], mode="markers", name=str(year),
                        marker={"color": t["series"][i], "size": 9, "opacity": 0.9,
                                "line": {"color": t["surface"], "width": 1}},
                        text=part["ticker"], hovertemplate="%{text}<br>%{x:.2f}<extra></extra>")
    fig.update_yaxes(categoryorder="array", categoryarray=sectors[::-1])
    fig.update_xaxes(title="Net tone of the management discussion")
    card_chart("sector", "Net tone by sector and year",
               "Industrials sit lowest, which is why the tests use tone relative to peers and "
               "not the raw score.", fig)

    ranked = panel.sort_values("tone_adj")
    cols = st.columns(2)
    for col, key, title, part in [(cols[0], "low", "Least positive against peers", ranked.head(8)),
                                  (cols[1], "high", "Most positive against peers",
                                   ranked.tail(8).iloc[::-1])]:
        rows = [[r["ticker"], str(r["fy"]), r["sector"], signed(r["tone_adj"], 2)]
                for _, r in part.iterrows()]
        with col, st.container(border=True, key=f"card_{key}"):
            st.markdown(theme.card_title(title, "Eight reports, tone minus the sector-year "
                                                "average."), unsafe_allow_html=True)
            st.markdown(theme.table(["Company", "Year", "Sector", "Vs peers"], rows, {3}),
                        unsafe_allow_html=True)

    fig = go.Figure(go.Scatter(
        x=llm["net_tone"], y=llm["llm_rating"], mode="markers", text=llm["ticker"],
        marker={"color": t["series"][0], "size": 10, "line": {"color": t["surface"], "width": 1}},
        hovertemplate="%{text}<br>word list %{x:.2f}<br>model rating %{y}<extra></extra>"))
    fig.update_xaxes(title="Word-list net tone")
    fig.update_yaxes(title="Model rating", dtick=1, range=[-3.5, 3.5])
    card_chart("llm", "Does a language model agree with the word list?",
               f"The same model was asked to rate {int(agree['n'])} reports from {MINUS}3 to +3, "
               f"with names and years removed. The rank correlation with the word list is "
               f"{signed(agree['spearman_rho'], 2)}, with a bootstrap 95% interval of "
               f"{signed(agree['ci_low'], 2)} to {signed(agree['ci_high'], 2)}. With only "
               f"{int(agree['n'])} reports not much can be said, but there is no sign that "
               f"they agree.", fig)


def findings() -> None:
    results, regs = load("results.csv"), load("regressions.csv")
    power, rank = load("power.csv"), load("rank_correlation.csv")
    top("Findings",
        "Each year the 50 firms were split into the most and the least positive fifth, using "
        "tone relative to peers, and what happened next was compared. The bars show the most "
        "positive group minus the least positive group.")
    t = theme.tokens()
    outcomes = {"bhar": ("Return minus SPY over 12 months",
                         "Percentage points. A bar whose interval crosses zero is a gap that "
                         "cannot be told from chance."),
                "revenue_growth": ("Revenue growth in the following year",
                                   "Percentage points, from the next year's 10-K.")}
    for outcome, (title, caption) in outcomes.items():
        part = results[results["outcome"] == outcome]
        diff = part["diff"].to_numpy()
        labels = [f"{name}<br><b>{signed(d * 100)}</b>" for name, d in
                  zip(part["sample"], diff, strict=True)]
        fig = go.Figure(go.Bar(
            x=labels, y=diff * 100, width=0.4, marker_color=theme.signed_colours(diff),
            error_y={"type": "data", "symmetric": False,
                     "array": (part["ci_high"] - part["diff"]) * 100,
                     "arrayminus": (part["diff"] - part["ci_low"]) * 100,
                     "color": t["ink3"], "thickness": 1.2, "width": 4},
            customdata=part[["ci_low", "ci_high", "p"]].to_numpy() * [100, 100, 1],
            hovertemplate="Gap %{y:+.1f} points<br>95% interval %{customdata[0]:+.1f} to "
                          "%{customdata[1]:+.1f}<br>p = %{customdata[2]:.2f}<extra></extra>"))
        fig.update_layout(showlegend=False)
        fig.update_xaxes(type="category")
        fig.update_yaxes(zeroline=True, zerolinecolor=t["line_strong"], title="Percentage points")
        card_chart(outcome, title, caption, fig)

    pooled = results[results["sample"] == "pooled"].set_index("outcome")
    r, g = pooled.loc["bhar"], pooled.loc["revenue_growth"]
    reg = regs[regs["measure"] == "net tone"].set_index("outcome")
    mdd = power.set_index("outcome").loc["bhar", "mdd_30_vs_30"]
    with st.container(border=True, key="card_text"):
        st.markdown(theme.card_title("What the tests show"), unsafe_allow_html=True)
        st.markdown(f"""<div class="lg-body">
<p>Pooled over the three years, the 30 most positive reports returned {pp(r['mean_top'])} points
against SPY and the 30 least positive returned {pp(r['mean_bottom'])}. The gap is
{pp(r['diff'])} points (95% interval {pp(r['ci_low'])} to {pp(r['ci_high'])}, p = {r['p']:.2f}).
Revenue growth tells the same story. It was {pct(g['mean_top'])} for the positive group and
{pct(g['mean_bottom'])} for the negative group, a gap of {pp(g['diff'])} points
(interval {pp(g['ci_low'])} to {pp(g['ci_high'])}, p = {g['p']:.2f}).</p>
<p>A regression on all 150 reports, with year and sector effects and errors clustered by
company, gives {pp(reg.loc['bhar', 'coef'])} points of return (p = {reg.loc['bhar', 'p']:.2f})
and {pp(reg.loc['revenue_growth', 'coef'])} points of revenue growth
(p = {reg.loc['revenue_growth', 'p']:.2f}) for each standard deviation of tone.</p>
<p>None of this shows that there is no effect. With 30 firms in each group, a gap would need to be about
{mdd * 100:.0f} points to be found 80% of the time, so a modest real effect would go unseen.</p>
</div>""", unsafe_allow_html=True)

    names = {"bhar": "Return minus SPY", "revenue_growth": "Revenue growth"}
    rows = [[r["sample"], names[r["outcome"]], str(r["n_top"]), str(r["n_bottom"]),
             pp(r["mean_top"]), pp(r["mean_bottom"]), pp(r["diff"]),
             f"{pp(r['ci_low'])} to {pp(r['ci_high'])}", f"{r['p']:.2f}"]
            for _, r in results.sort_values(["outcome", "sample"]).iterrows()]
    rho = rank.set_index("outcome")
    with st.container(border=True, key="card_results"):
        st.markdown(theme.card_title(
            "All the tests",
            f"Means and gaps are in percentage points. Rank correlation of tone with return is "
            f"{signed(rho.loc['bhar', 'spearman_rho'], 2)} (p = {rho.loc['bhar', 'p']:.2f}), "
            f"and with revenue growth {signed(rho.loc['revenue_growth', 'spearman_rho'], 2)} "
            f"(p = {rho.loc['revenue_growth', 'p']:.2f})."), unsafe_allow_html=True)
        st.markdown(theme.table(
            ["Sample", "Outcome", "n top", "n bottom", "Mean top", "Mean bottom", "Gap",
             "95% interval", "p"], rows, {2, 3, 4, 5, 6, 7, 8}), unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(page_title="Annual report analyser", layout="wide")
    theme.register()
    st.markdown(theme.css(), unsafe_allow_html=True)
    pages = [st.Page(overview, title="Overview", url_path="overview", default=True),
             st.Page(company, title="Company", url_path="company"),
             st.Page(tone, title="Tone", url_path="tone"),
             st.Page(findings, title="Findings", url_path="findings")]
    nav = st.navigation(pages, position="hidden")
    with st.container(key="topnav"):
        for col, page in zip(st.columns(len(pages)), pages, strict=True):
            col.page_link(page, label=page.title)
    nav.run()
    st.markdown(
        '<div class="lg-footer">Figures are read from SEC 10-K filings and checked against SEC '
        "XBRL data. Prices are from Yahoo Finance. Tone uses the Loughran and McDonald word "
        "lists.</div>", unsafe_allow_html=True)


if __name__ == "__main__":
    main()
