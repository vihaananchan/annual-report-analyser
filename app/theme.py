"""Ledger theme for the dashboard: colour tokens, a Plotly template and a little CSS.

The Streamlit theme itself lives in .streamlit/config.toml. This file covers what that file
cannot, which is the chart template and the card and status styling.
"""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

TOKENS = {
    "light": {
        "page": "#F6F5F1", "surface": "#FFFFFF", "surface2": "#F0EFEA", "ink": "#0F1B2D",
        "ink2": "#4A5568", "ink3": "#7B8494", "line": "#E4E2DC", "line_strong": "#CFCCC4",
        "primary": "#1E4E79", "accent": "#B8801A", "good": "#1F7A4A", "warning": "#9A6700",
        "critical": "#B42318",
        "series": ["#2B6CB0", "#B8801A", "#13A08C", "#C05621", "#6B5FB5", "#6F8A1F"],
        "pos": "#2B6CB0", "neg": "#C05621", "mid": "#E9E7E2",
        "ramp": ["#EAF1F8", "#173E61"],
    },
    "dark": {
        "page": "#0B1220", "surface": "#111A2B", "surface2": "#18233A", "ink": "#E8ECF2",
        "ink2": "#A3AEC0", "ink3": "#75819A", "line": "#22304A", "line_strong": "#34425E",
        "primary": "#6FA0D8", "accent": "#C9932F", "good": "#4CC38A", "warning": "#E0A93B",
        "critical": "#F06A5E",
        "series": ["#4F8FD6", "#C9932F", "#26B39B", "#DD7040", "#8F84DC", "#8AA63A"],
        "pos": "#4F8FD6", "neg": "#DD7040", "mid": "#2A3448",
        "ramp": ["#1B2A44", "#B3D0F0"],
    },
}
FONT = "Inter, system-ui, sans-serif"
MONO = "JetBrains Mono, ui-monospace, monospace"


def mode() -> str:
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def tokens() -> dict:
    return TOKENS[mode()]


def template(name: str | None = None) -> go.layout.Template:
    t = TOKENS[name or mode()]
    return go.layout.Template(layout=go.Layout(
        font={"family": FONT, "size": 13, "color": t["ink"]},
        paper_bgcolor=t["surface"],
        plot_bgcolor=t["surface"],
        colorway=t["series"],
        margin={"l": 8, "r": 16, "t": 40, "b": 8},
        title={"font": {"size": 14, "color": t["ink"]}, "x": 0, "xanchor": "left"},
        xaxis={"gridcolor": t["line"], "linecolor": t["line_strong"], "zeroline": False,
               "tickfont": {"color": t["ink2"], "size": 12}, "title": {"font": {"size": 12}},
               "ticks": "outside", "tickcolor": t["line_strong"], "automargin": True},
        yaxis={"gridcolor": t["line"], "linecolor": t["line_strong"], "zeroline": False,
               "tickfont": {"color": t["ink2"], "size": 12}, "title": {"font": {"size": 12}},
               "automargin": True},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0,
                "font": {"size": 12, "color": t["ink2"]}, "bgcolor": "rgba(0,0,0,0)"},
        hoverlabel={"bgcolor": t["surface2"], "bordercolor": t["line_strong"],
                    "font": {"family": FONT, "size": 12, "color": t["ink"]}},
        bargap=0.35,
    ))


def register() -> None:
    pio.templates["ledger_light"] = template("light")
    pio.templates["ledger_dark"] = template("dark")


def style(fig: go.Figure, height: int = 340) -> go.Figure:
    """Apply the Ledger template for the current theme to a figure."""
    fig.update_layout(template=template(), height=height)
    return fig


def signed_colours(values) -> list[str]:
    """Blue for positive, rust for negative. Never red and green."""
    t = tokens()
    return [t["pos"] if v >= 0 else t["neg"] for v in values]


def css() -> str:
    t = tokens()
    return f"""
<style>
  .stApp {{ font-variant-numeric: tabular-nums; }}
  .js-plotly-plot text, [data-testid="stMetricValue"], [data-testid="stDataFrame"] {{
    font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1;
  }}
  h1, h2, h3 {{ letter-spacing: -0.01em; }}
  .ledger-card {{
    background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 6px;
    padding: 16px 20px; box-shadow: 0 1px 2px rgba(15,27,45,0.06);
  }}
  .ledger-card .label {{ color: {t["ink2"]}; font-size: 0.8125rem; font-weight: 500; }}
  .ledger-card .value {{ color: {t["ink"]}; font-size: 2rem; font-weight: 600; line-height: 1.2;
    font-variant-numeric: tabular-nums; }}
  .ledger-card .note {{ color: {t["ink3"]}; font-size: 0.75rem; margin-top: 4px; }}
  .ledger-rule {{ border: 0; border-top: 1px solid {t["line"]}; margin: 24px 0; }}
  .ledger-caption {{ color: {t["ink3"]}; font-size: 0.8125rem; }}
  .status {{ display: inline-flex; align-items: center; gap: 6px; font-size: 0.8125rem;
    font-weight: 500; }}
  .status .dot {{ width: 8px; height: 8px; border-radius: 2px; display: inline-block; }}
  .status.good {{ color: {t["good"]}; }} .status.good .dot {{ background: {t["good"]}; }}
  .status.warning {{ color: {t["warning"]}; }}
  .status.warning .dot {{ background: {t["warning"]}; border-radius: 50%; }}
  .status.critical {{ color: {t["critical"]}; }}
  .status.critical .dot {{ background: {t["critical"]}; transform: rotate(45deg); }}
  [data-testid="stSidebar"] {{ border-right: 1px solid {t["line"]}; }}
</style>
"""


def card(label: str, value: str, note: str = "") -> str:
    extra = f'<div class="note">{note}</div>' if note else ""
    return (f'<div class="ledger-card"><div class="label">{label}</div>'
            f'<div class="value">{value}</div>{extra}</div>')


def status(kind: str, text: str) -> str:
    """A status mark with a distinct shape and a word, so colour is never the only cue."""
    return f'<span class="status {kind}"><span class="dot"></span>{text}</span>'
