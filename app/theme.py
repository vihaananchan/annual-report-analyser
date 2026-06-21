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
        xaxis={"gridcolor": t["line"], "showgrid": False, "linecolor": t["line_strong"], "zeroline": False,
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
    margin = {"l": 8, "r": 16, "t": 8 if fig.layout.showlegend is False else 36, "b": 8}
    tpl = template()
    # Set the values on the layout itself too. Streamlit's own chart theme would otherwise
    # win over a template and tint the plot area.
    fig.update_layout(template=tpl)
    fig.update_layout(tpl.layout.to_plotly_json())
    fig.update_layout(height=height, margin=margin)
    return fig


def signed_colours(values) -> list[str]:
    """Blue for positive, rust for negative. Never red and green."""
    t = tokens()
    return [t["pos"] if v >= 0 else t["neg"] for v in values]


def css() -> str:
    t = tokens()
    return f"""
<style>
  /* Streamlit's own header, toolbar and sidebar are hidden. The page menu is built below. */
  [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
  [data-testid="stStatusWidget"], [data-testid="stSidebar"],
  [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"],
  #MainMenu, footer {{ display: none !important; }}

  .block-container {{ max-width: 1120px; padding: 1.5rem 2rem 4rem; }}
  @media (max-width: 640px) {{ .block-container {{ padding: 1.5rem 1rem 3rem; }} }}

  /* page menu */
  .st-key-topnav {{ margin-bottom: 24px; border-bottom: 1px solid {t["line"]}; padding-bottom: 8px; }}
  .st-key-topnav [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; gap: 4px; }}
  .st-key-topnav [data-testid="stColumn"] {{ min-width: 0; flex: 1 1 0; width: auto; }}
  .st-key-topnav a {{ justify-content: center; border-radius: 4px; padding: 6px 8px;
    font-size: 0.875rem; color: {t["ink2"]}; text-decoration: none; }}
  .st-key-topnav a p {{ margin: 0; font-size: 0.875rem; }}
  .st-key-topnav a:hover {{ background: {t["surface2"]}; }}
  .st-key-topnav a[aria-current="page"], .st-key-topnav a[aria-current="page"] p {{
    background: {t["surface2"]}; color: {t["ink"]}; font-weight: 600; }}
  @media (min-width: 641px) {{ .st-key-topnav {{ max-width: 28rem; }} }}
  .lg-footer {{ color: {t["ink3"]}; font-size: 0.75rem; line-height: 1.5; margin-top: 32px;
    padding-top: 16px; border-top: 1px solid {t["line"]}; }}

  /* type */
  .lg-eyebrow {{ color: {t["ink3"]}; font-size: 0.75rem; font-weight: 500; letter-spacing: 0.04em;
    text-transform: uppercase; margin-bottom: 4px; }}
  .lg-title {{ color: {t["ink"]}; font-size: 1.75rem; font-weight: 600; line-height: 1.2;
    letter-spacing: -0.015em; margin: 0 0 8px; }}
  .lg-lead {{ color: {t["ink2"]}; font-size: 1rem; line-height: 1.55; max-width: 46rem;
    margin: 0 0 24px; }}
  .lg-card-title {{ color: {t["ink"]}; font-size: 1rem; font-weight: 600; margin: 0 0 4px; }}
  .lg-caption {{ color: {t["ink2"]}; font-size: 0.8125rem; line-height: 1.5; margin: 0 0 12px; }}
  .lg-body {{ color: {t["ink"]}; font-size: 0.9375rem; line-height: 1.6; }}
  .lg-body p {{ margin: 0 0 12px; }}

  /* cards. st.container(border=True, key="card_...") */
  [class*="st-key-card"] {{
    background: {t["surface"]}; border: 1px solid {t["line"]} !important; border-radius: 6px;
    padding: 24px !important; box-shadow: 0 1px 2px rgba(15,27,45,0.06); margin-bottom: 8px;
  }}
  @media (max-width: 640px) {{ [class*="st-key-card"] {{ padding: 16px !important; }} }}

  /* stat tiles */
  .lg-tile {{ background: {t["surface"]}; border: 1px solid {t["line"]}; border-radius: 6px;
    padding: 20px 24px; box-shadow: 0 1px 2px rgba(15,27,45,0.06); height: 100%; }}
  .lg-tile .label {{ color: {t["ink2"]}; font-size: 0.75rem; font-weight: 500; }}
  .lg-tile .value {{ color: {t["ink"]}; font-size: 1.875rem; font-weight: 600; line-height: 1.25;
    margin: 4px 0; font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }}
  .lg-tile .note {{ color: {t["ink3"]}; font-size: 0.75rem; line-height: 1.4; }}

  /* tables */
  .lg-table-wrap {{ overflow-x: auto; }}
  table.lg-table, table.lg-table th, table.lg-table td {{ border: 0; }}
  table.lg-table {{ background: transparent; }}
  table.lg-table {{ width: 100%; border-collapse: collapse; font-size: 0.8125rem;
    font-variant-numeric: tabular-nums; }}
  table.lg-table th {{ text-align: left; color: {t["ink2"]}; font-weight: 500; padding: 8px 12px;
    border-bottom: 1px solid {t["line_strong"]}; white-space: nowrap; background: transparent; }}
  table.lg-table td {{ padding: 10px 12px; border-bottom: 1px solid {t["line"]}; color: {t["ink"]}; }}
  table.lg-table tr:last-child td {{ border-bottom: 0; }}
  table.lg-table .r {{ text-align: right; }}
  table.lg-table .m {{ color: {t["ink3"]}; }}

  @media (max-width: 640px) {{
    table.lg-table {{ font-size: 0.75rem; }}
    table.lg-table th, table.lg-table td {{ padding: 8px 6px; }}
    .lg-tile {{ padding: 16px; }}
    .lg-tile .value {{ font-size: 1.5rem; }}
    .lg-title {{ font-size: 1.5rem; }}
  }}

  /* status */
  .status {{ display: inline-flex; align-items: center; gap: 6px; font-size: 0.8125rem;
    font-weight: 500; white-space: nowrap; }}
  .status .dot {{ width: 8px; height: 8px; border-radius: 2px; display: inline-block; }}
  .status.good {{ color: {t["good"]}; }} .status.good .dot {{ background: {t["good"]}; }}
  .status.warning {{ color: {t["warning"]}; }}
  .status.warning .dot {{ background: {t["warning"]}; border-radius: 50%; }}
  .status.critical {{ color: {t["critical"]}; }}
  .status.critical .dot {{ background: {t["critical"]}; transform: rotate(45deg); }}
</style>
"""


def header(eyebrow: str, title: str, lead: str) -> str:
    return (f'<div class="lg-eyebrow">{eyebrow}</div><div class="lg-title">{title}</div>'
            f'<p class="lg-lead">{lead}</p>')


def tile(label: str, value: str, note: str = "") -> str:
    extra = f'<div class="note">{note}</div>' if note else ""
    return (f'<div class="lg-tile"><div class="label">{label}</div>'
            f'<div class="value">{value}</div>{extra}</div>')


def card_title(title: str, caption: str = "") -> str:
    cap = f'<div class="lg-caption">{caption}</div>' if caption else ""
    return f'<div class="lg-card-title">{title}</div>{cap}'


def table(headers: list[str], rows: list[list[str]], right: set[int] | None = None) -> str:
    """A plain HTML table. Columns whose index is in `right` are right aligned."""
    right = right or set()
    head = "".join(f'<th class="{"r" if i in right else ""}">{h}</th>'
                   for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td class="{"r" if i in right else ""}">{c}</td>'
                         for i, c in enumerate(row)) + "</tr>" for row in rows)
    return (f'<div class="lg-table-wrap"><table class="lg-table"><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def status(kind: str, text: str) -> str:
    """A status mark with a distinct shape and a word, so colour is never the only cue."""
    return f'<span class="status {kind}"><span class="dot"></span>{text}</span>'
