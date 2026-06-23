"""Tone of each MD&A, scored with the Loughran-McDonald finance word lists.

Net tone = (positive - negative) / (positive + negative), counted over every word in the
MD&A. The score is then demeaned within each sector and year, so a firm is compared with
its peers in the same year and not with firms in other industries or other years.

The dictionary is free for academic research (sraf.nd.edu). It is downloaded to
data/raw and is not stored in the repository.
"""
import json
import re
import urllib.request

import pandas as pd

from config import DATA, RAW
from src.sections import SECTION_DIR

LM_URL = "https://drive.google.com/uc?export=download&id=1iq2RUf8qGFEAk1g8wQntP3habOnR3fXF"
LM_FILE = RAW / "lm_dictionary.csv"
WORD = re.compile(r"[A-Za-z]+")


def load_dictionary() -> tuple[set[str], set[str]]:
    if not LM_FILE.exists():
        req = urllib.request.Request(LM_URL, headers={"User-Agent": "Mozilla/5.0"})
        LM_FILE.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    header = LM_FILE.read_text(errors="replace").split("\n", 1)[0]
    if not header.startswith("Word,Seq_num"):
        LM_FILE.unlink()
        raise RuntimeError(
            "The Loughran and McDonald download is not the expected CSV file. Google Drive may "
            "have returned a web page. Download the Master Dictionary from "
            "sraf.nd.edu/loughranmcdonald-master-dictionary and save it as "
            f"{LM_FILE} with its original header row.")
    table = pd.read_csv(LM_FILE, usecols=["Word", "Positive", "Negative"])
    positive = set(table.loc[table["Positive"] > 0, "Word"])
    negative = set(table.loc[table["Negative"] > 0, "Word"])
    return positive, negative


def score_text(text: str, positive: set[str], negative: set[str]) -> dict:
    words = [w.upper() for w in WORD.findall(text)]
    pos = sum(w in positive for w in words)
    neg = sum(w in negative for w in words)
    net = (pos - neg) / (pos + neg) if pos + neg else float("nan")
    return {"words": len(words), "positive": pos, "negative": neg, "net_tone": net,
            "negative_share": neg / len(words) if words else float("nan")}


def demean(table: pd.DataFrame, column: str = "net_tone") -> pd.Series:
    """Subtract the sector-year average, so 0 means typical for its peers."""
    return table[column] - table.groupby(["sector", "fy"])[column].transform("mean")


def add_quintiles(table: pd.DataFrame, column: str = "tone_adj") -> pd.Series:
    """Quintile within each year, 1 = least positive, 5 = most positive."""
    def split(values: pd.Series) -> pd.Series:
        ranks = values.rank(method="first")
        return pd.cut(ranks, bins=5, labels=[1, 2, 3, 4, 5]).astype(int)

    return table.groupby("fy", group_keys=False)[column].apply(split)


def main() -> None:
    positive, negative = load_dictionary()
    filings = pd.read_csv(DATA / "filings.csv")
    rows = []
    for _, f in filings.iterrows():
        sections = json.loads((SECTION_DIR / f"{f['ticker']}_{f['fy']}.json").read_text())
        rows.append({"ticker": f["ticker"], "sector": f["sector"], "fy": f["fy"],
                     **score_text(sections["mdna"], positive, negative)})
    table = pd.DataFrame(rows)
    table["tone_adj"] = demean(table)
    table["quintile"] = add_quintiles(table)
    table.round(5).to_csv(DATA / "tone.csv", index=False)
    print(table.groupby("fy")[["words", "net_tone", "negative_share"]].mean().round(3))
    print(table.groupby("sector")["net_tone"].mean().round(3))


if __name__ == "__main__":
    main()
