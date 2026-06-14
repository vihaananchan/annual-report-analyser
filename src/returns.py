"""Twelve-month returns after each filing, compared with the S&P 500 (SPY).

Clock: the return starts at the first close after the filing was accepted by EDGAR.
A filing accepted before 16:00 New York time on a trading day starts at that day's close.
Anything later, or on a weekend or holiday, starts at the next trading day's close. The
return ends at the last close on or before one calendar year after the start date.

Measure: buy-and-hold abnormal return = stock return minus SPY return over the same dates,
using dividend and split adjusted closes.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from config import BENCHMARK, DATA, RAW

NEW_YORK = ZoneInfo("America/New_York")
MARKET_CLOSE_HOUR = 16
PRICE_FILE = RAW / "prices.csv"
PRICE_START, PRICE_END = "2021-12-01", "2026-06-01"


def start_date(accepted_utc: str, trading_days: pd.DatetimeIndex) -> pd.Timestamp:
    """Date of the first close after the acceptance time."""
    when = datetime.fromisoformat(accepted_utc.replace("Z", "+00:00")).astimezone(NEW_YORK)
    day = pd.Timestamp(when.date())
    after_close = when.hour >= MARKET_CLOSE_HOUR
    index = trading_days.searchsorted(day, side="right" if after_close else "left")
    if day in trading_days and not after_close:
        index = trading_days.get_loc(day)
    return trading_days[index]


def end_date(start: pd.Timestamp, trading_days: pd.DatetimeIndex) -> pd.Timestamp | None:
    """Last close on or before one year after the start. None if the data stop too early."""
    target = start + pd.DateOffset(years=1)
    if trading_days[-1] < target - timedelta(days=4):
        return None
    index = trading_days.searchsorted(target, side="right") - 1
    return trading_days[index]


def download_prices(tickers: list[str]) -> pd.DataFrame:
    if not PRICE_FILE.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        data = yf.download(sorted({*tickers, BENCHMARK}), start=PRICE_START, end=PRICE_END,
                           auto_adjust=True, progress=False)["Close"]
        data.to_csv(PRICE_FILE)
    return pd.read_csv(PRICE_FILE, index_col=0, parse_dates=True)


def holding_return(series: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> float:
    return float(series.loc[end] / series.loc[start] - 1)


def build_returns() -> pd.DataFrame:
    filings = pd.read_csv(DATA / "filings.csv")
    prices = download_prices(sorted(filings["ticker"].unique()))
    days = prices[BENCHMARK].dropna().index
    rows = []
    for _, f in filings.iterrows():
        row = {"ticker": f["ticker"], "fy": f["fy"], "accepted_utc": f["accepted_utc"]}
        series = prices[f["ticker"]].dropna() if f["ticker"] in prices else pd.Series(dtype=float)
        start = start_date(f["accepted_utc"], days)
        end = end_date(start, days)
        row.update({"start": start.date(), "end": end.date() if end is not None else None})
        if end is not None and start in series.index and end in series.index:
            stock = holding_return(series, start, end)
            bench = holding_return(prices[BENCHMARK], start, end)
            row.update({"stock_return": stock, "spy_return": bench, "bhar": stock - bench})
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    out = build_returns()
    out.round(5).to_csv(DATA / "returns.csv", index=False)
    print(out["bhar"].notna().sum(), "of", len(out), "returns computed")
    print(out.groupby("fy")["bhar"].agg(["count", "mean", "std"]).round(3))
    print(out[out["bhar"].isna()].to_string())


if __name__ == "__main__":
    main()
