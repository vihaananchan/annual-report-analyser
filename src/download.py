"""Find and download the 10-K filings for the sampled companies from SEC EDGAR."""
import os
import time
from datetime import date, timedelta

import pandas as pd
import requests

from config import DATA, PER_SECTOR, RAW, SECTORS, TONE_YEARS

FILINGS_DIR = RAW / "filings"
MIN_GAP = 0.15  # seconds between requests, about 6 a second, under the SEC limit of 10
_last = [0.0]


def sec_get(url: str) -> requests.Response:
    """GET with a User-Agent from the environment, a request gap and simple retries."""
    headers = {"User-Agent": os.environ["SEC_USER_AGENT"], "Accept-Encoding": "gzip"}
    for attempt in range(5):
        wait = MIN_GAP - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        resp = requests.get(url, headers=headers, timeout=60)
        if resp.status_code in (429, 500, 502, 503):
            time.sleep(2 ** attempt)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()
    return resp


def fiscal_year(period_end: str) -> int:
    """Name a fiscal year by the calendar year it ends in.

    A 52 or 53 week year can end a day or two into January, so shift back two weeks first.
    """
    return (date.fromisoformat(period_end) - timedelta(days=14)).year


def list_10ks(cik: str) -> pd.DataFrame:
    """All original 10-K filings for a company, from the submissions API."""
    base = sec_get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()
    blocks = [base["filings"]["recent"]]
    for extra in base["filings"]["files"]:
        blocks.append(sec_get(f"https://data.sec.gov/submissions/{extra['name']}").json())
    frame = pd.concat([pd.DataFrame(b) for b in blocks], ignore_index=True)
    frame = frame[frame["form"] == "10-K"].copy()
    frame["fy"] = frame["reportDate"].map(fiscal_year)
    frame["cik"] = cik
    frame = frame.rename(columns={
        "accessionNumber": "accession",
        "reportDate": "period_end",
        "filingDate": "filing_date",
        "acceptanceDateTime": "accepted_utc",
        "primaryDocument": "document",
    })
    cols = ["cik", "fy", "accession", "period_end", "filing_date", "accepted_utc", "document"]
    return frame[cols].sort_values("accepted_utc")


def pick_years(tenks: pd.DataFrame) -> pd.DataFrame:
    """One filing per sample year. If a year has two, the last one filed is kept."""
    wanted = tenks[tenks["fy"].isin(TONE_YEARS)]
    return wanted.drop_duplicates("fy", keep="last").sort_values("fy")


def filing_url(row: pd.Series) -> str:
    folder = row["accession"].replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(row['cik'])}/{folder}/{row['document']}"


def raw_path(ticker: str, fy: int):
    return FILINGS_DIR / f"{ticker}_{fy}.html"


def choose_companies() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Walk each sector's shuffled list until ten companies have all three 10-Ks."""
    cands = pd.read_csv(DATA / "candidates.csv", dtype={"cik": str})
    chosen, filings, skipped = [], [], []
    for sector in SECTORS:
        kept = 0
        for _, co in cands[cands["sector"] == sector].sort_values("rank").iterrows():
            if kept == PER_SECTOR:
                break
            years = pick_years(list_10ks(co["cik"]))
            if len(years) < len(TONE_YEARS):
                have = ",".join(str(y) for y in years["fy"])
                skipped.append({**co.to_dict(), "reason": f"10-K found only for {have or 'none'}"})
                continue
            kept += 1
            chosen.append(co.to_dict())
            years = years.assign(ticker=co["ticker"], sector=sector)
            filings.append(years)
    skipped_cols = [*cands.columns, "reason"]
    return (
        pd.DataFrame(chosen),
        pd.concat(filings, ignore_index=True),
        pd.DataFrame(skipped, columns=skipped_cols),
    )


def download_all(filings: pd.DataFrame) -> None:
    FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    for _, row in filings.iterrows():
        path = raw_path(row["ticker"], row["fy"])
        if path.exists():
            continue
        path.write_bytes(sec_get(filing_url(row)).content)
        print("saved", path.name)


def main() -> None:
    chosen, filings, skipped = choose_companies()
    chosen.to_csv(DATA / "universe.csv", index=False)
    filings = filings[["ticker", "sector", "fy", "cik", "accession", "period_end",
                       "filing_date", "accepted_utc", "document"]]
    filings.to_csv(DATA / "filings.csv", index=False)
    skipped.to_csv(DATA / "replacements.csv", index=False)  # empty if nobody was replaced
    print(f"{len(chosen)} companies, {len(filings)} filings, {len(skipped)} replaced")
    download_all(filings)


if __name__ == "__main__":
    main()
