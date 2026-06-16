"""Ask Claude Haiku to rate the tone of 20 MD&As, then compare with the word-list score.

Company names, tickers and years are removed from the text first. Without that the model
could lean on what it remembers about how the firm did after the report, which would leak
the outcome into the rating.
"""
import json
import random
import re

import anthropic
import numpy as np
import pandas as pd
from scipy import stats

from config import DATA, MODEL, RAW, SEED
from src.extract import log_cost, total_cost
from src.sections import SECTION_DIR

N_REPORTS = 20
BOOTSTRAP = 10_000
RATING_DIR = RAW / "llm_tone"

SYSTEM = (
    "You rate the tone of the Management's Discussion and Analysis section of a US company "
    "annual report. Judge how positive or negative management's own account of the business "
    "is, covering results, conditions and outlook. Give a whole number from -3 to +3: "
    "-3 very negative, 0 balanced, +3 very positive. Judge the wording and the news it reports, "
    "not facts you may know about the company."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "rating": {"type": "integer", "enum": [-3, -2, -1, 0, 1, 2, 3]},
        "reason": {"type": "string"},
    },
    "required": ["rating", "reason"],
    "additionalProperties": False,
}
YEAR = re.compile(r"\b(19|20)\d{2}\b")
FISCAL = re.compile(r"\b(fiscal|fy)\s*'?\d{2,4}\b", re.I)


def anonymise(text: str, name: str, ticker: str) -> str:
    """Remove the company name, ticker and any year from the text."""
    short = re.sub(r"[,.]?\s*(Inc|Corp|Corporation|Company|Co|Ltd|plc|Holdings|\(The\))\.?$", "",
                   name, flags=re.I).strip()
    for term in sorted({name, short, short.split()[0] if short else "", ticker}, key=len,
                       reverse=True):
        if len(term) >= 2:
            text = re.sub(rf"\b{re.escape(term)}\b", "the Company", text, flags=re.I)
    text = FISCAL.sub("fiscal [year]", text)
    return YEAR.sub("[year]", text)


def pick_reports(tone: pd.DataFrame) -> pd.DataFrame:
    """About a third from each tercile of tone, no company twice, fixed seed."""
    rng = random.Random(f"{SEED}-llm-tone")
    tone = tone.assign(tercile=pd.qcut(tone["net_tone"], 3, labels=[1, 2, 3]).astype(int))
    quota = {1: 7, 2: 6, 3: 7}
    chosen, used = [], set()
    for tercile, count in quota.items():
        pool = tone[tone["tercile"] == tercile].to_dict("records")
        rng.shuffle(pool)
        for row in pool:
            if row["ticker"] not in used and sum(c["tercile"] == tercile for c in chosen) < count:
                chosen.append(row)
                used.add(row["ticker"])
    return pd.DataFrame(chosen)


def rate(client, text: str) -> dict:
    message = client.messages.create(
        model=MODEL, max_tokens=300, temperature=0, system=SYSTEM,
        messages=[{"role": "user", "content": f"<mdna>\n{text}\n</mdna>"}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    return json.loads(next(b.text for b in message.content if b.type == "text")), message.usage


def bootstrap_rho(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    n, draws = len(x), []
    for _ in range(BOOTSTRAP):
        idx = rng.integers(0, n, n)
        if len(set(x[idx])) < 2 or len(set(y[idx])) < 2:
            continue
        draws.append(stats.spearmanr(x[idx], y[idx])[0])
    low, high = np.percentile(draws, [2.5, 97.5])
    return float(low), float(high)


def main() -> None:
    tone = pd.read_csv(DATA / "tone.csv")
    names = pd.read_csv(DATA / "universe.csv").set_index("ticker")["name"]
    picked = pick_reports(tone)
    client = anthropic.Anthropic()
    RATING_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for _, r in picked.iterrows():
        key = f"{r['ticker']}_{r['fy']}"
        path = RATING_DIR / f"{key}.json"
        if not path.exists():
            sections = json.loads((SECTION_DIR / f"{key}.json").read_text())
            text = anonymise(sections["mdna"], names[r["ticker"]], r["ticker"])
            result, usage = rate(client, text)
            log_cost(f"tone_{key}", usage, batch=False)
            path.write_text(json.dumps(result))
        rating = json.loads(path.read_text())["rating"]
        rows.append({"ticker": r["ticker"], "fy": r["fy"], "tercile": r["tercile"],
                     "net_tone": r["net_tone"], "llm_rating": rating})
    table = pd.DataFrame(rows)
    table.round(5).to_csv(DATA / "llm_tone.csv", index=False)
    rho, p = stats.spearmanr(table["net_tone"], table["llm_rating"])
    low, high = bootstrap_rho(table["net_tone"].to_numpy(), table["llm_rating"].to_numpy())
    pd.DataFrame([{"n": len(table), "spearman_rho": rho, "p": p, "ci_low": low,
                   "ci_high": high}]).round(4).to_csv(DATA / "llm_agreement.csv", index=False)
    print(table.to_string(index=False))
    print(f"Spearman rho {rho:.3f} (p {p:.4f}), bootstrap 95% CI {low:.3f} to {high:.3f}")
    print(f"spent so far ${total_cost():.3f}")


if __name__ == "__main__":
    main()
