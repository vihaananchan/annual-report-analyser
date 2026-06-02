"""Pick the sample: S&P 500 members on 1 Jan 2023, ten at random per sector.

The membership list comes from github.com/fja05680/sp500 (MIT licence). Sector
and CIK come from the current constituents file in the same repository. Members
that have since left the index have no sector there, so they cannot be drawn.
Because the study needs three consecutive 10-Ks, most of them would have been
dropped later anyway, but the write-up treats this as a survivorship limit.
"""
import csv
import io
import random
import urllib.request
from urllib.parse import quote

import pandas as pd

from config import DATA, INDEX_DATE, PER_SECTOR, RAW, SECTORS, SEED

BASE = "https://raw.githubusercontent.com/fja05680/sp500/master/"
HISTORY = "S&P 500 Historical Components & Changes (Updated).csv"
CURRENT = "sp500.csv"

# ExxonMobil moved to a new holding company in 2025. Its old filings sit under the old CIK.
CIK_FIXES = {"XOM": "0000034088"}


def fetch(name: str) -> str:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / name.replace("&", "and").replace(" ", "_")
    if not path.exists():
        req = urllib.request.Request(BASE + quote(name), headers={"User-Agent": "universe-script"})
        path.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return path.read_text()


def members_on(date: str, history_text: str) -> list[str]:
    rows = list(csv.reader(history_text.splitlines()))[1:]
    before = [r for r in rows if r[0] <= date]
    return before[-1][1].split(",")


def build_candidates() -> pd.DataFrame:
    history = fetch(HISTORY)
    current = pd.read_csv(io.StringIO(fetch(CURRENT)), dtype={"CIK": str})
    members = members_on(INDEX_DATE, history)
    frame = current[current["Symbol"].isin(members) & current["GICS Sector"].isin(SECTORS)]
    names = {"Symbol": "ticker", "Security": "name", "GICS Sector": "sector", "CIK": "cik"}
    frame = frame.rename(columns=names)
    frame = frame[["ticker", "name", "sector", "cik"]].sort_values(["sector", "ticker"])
    frame["cik"] = frame["cik"].str.zfill(10)
    frame["cik"] = [CIK_FIXES.get(t, c) for t, c in zip(frame["ticker"], frame["cik"], strict=True)]

    out = []
    for sector in SECTORS:
        part = frame[frame["sector"] == sector].reset_index(drop=True)
        order = random.Random(f"{SEED}-{sector}").sample(range(len(part)), len(part))
        part = part.iloc[order].reset_index(drop=True)
        part["rank"] = range(1, len(part) + 1)
        out.append(part)
    return pd.concat(out, ignore_index=True)


def main() -> None:
    cands = build_candidates()
    cands.to_csv(DATA / "candidates.csv", index=False)
    chosen = cands[cands["rank"] <= PER_SECTOR]
    chosen.to_csv(DATA / "universe.csv", index=False)
    print(cands.groupby("sector").size().to_string())
    print(chosen.to_string(index=False))


if __name__ == "__main__":
    main()
