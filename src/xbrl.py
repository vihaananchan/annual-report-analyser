"""Official figures from the SEC companyfacts API, used as the ground truth.

A fact belongs to a filing when its accession number and its period end date both match.
Matching on the fiscal year label is not safe, because the 'fy' field in companyfacts is the
year of the filing that reported the fact, not the year the fact describes.
"""
import json
from datetime import date

import pandas as pd

from config import DATA, RAW
from src.download import sec_get

FACTS_DIR = RAW / "companyfacts"
YEAR_RANGE = (350, 380)  # days, so 52 and 53 week years both pass

# Tags tried in order. The first one with a value for the filing is used (revenue: the largest).
TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}

# Other concepts a model might read instead. Used to label a mismatch as 'wrong concept'.
ALTERNATIVES = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                "SalesRevenueGoodsNet", "RevenuesExcludingInterestAndDividends"],
    "net_income": ["ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic",
                   "IncomeLossFromContinuingOperations"],
    "equity": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "total_debt": ["LongTermDebt", "LongTermDebtNoncurrent",
                   "DebtLongtermAndShorttermCombinedAmount"],
    "cash": ["CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "capex": ["PaymentsToAcquireProductiveAssets", "PaymentsToAcquirePropertyPlantAndEquipment"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
}


def load_facts(cik: str) -> dict:
    FACTS_DIR.mkdir(parents=True, exist_ok=True)
    path = FACTS_DIR / f"{cik}.json"
    if not path.exists():
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
        path.write_bytes(sec_get(url).content)
    return json.loads(path.read_text())


def days_between(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def facts_of(facts: dict, tag: str, taxonomy: str = "us-gaap") -> list[dict]:
    node = facts["facts"].get(taxonomy, {}).get(tag)
    if not node:
        return []
    out = []
    for unit, items in node["units"].items():
        out.extend({**i, "unit": unit} for i in items)
    return out


def value_for(facts: dict, tag: str, accession: str, end: str, prior: bool = False):
    """Value of one tag reported in one filing for the period ending on `end`.

    With prior=True the same filing's comparison figure for the year before is returned.
    """
    target = date.fromisoformat(end)
    rows = []
    for fact in facts_of(facts, tag):
        if fact["accn"] != accession:
            continue
        gap = (date.fromisoformat(fact["end"]) - target).days
        wanted = abs(gap + 365) <= 10 if prior else gap == 0
        if not wanted:
            continue
        if "start" in fact:
            length = days_between(fact["start"], fact["end"])
            if not YEAR_RANGE[0] <= length <= YEAR_RANGE[1]:
                continue
        rows.append(fact)
    if not rows:
        return None
    rows.sort(key=lambda f: f.get("start", ""))
    return rows[0]["val"]


def largest_tag(facts, tags, accession, end, prior=False):
    """Revenue is tagged in several ways. The total is the largest of them."""
    found = [(value_for(facts, tag, accession, end, prior), tag) for tag in tags]
    found = [f for f in found if f[0] is not None]
    return max(found) if found else (None, None)


def first_tag(facts, tags, accession, end, prior=False):
    if tags is TAGS["revenue"]:
        return largest_tag(facts, tags, accession, end, prior)
    for tag in tags:
        value = value_for(facts, tag, accession, end, prior)
        if value is not None:
            return value, tag
    return None, None


def total_debt(facts, accession, end, prior=False):
    """Borrowings on the balance sheet, built from whichever debt tags the company uses."""
    def get(tag):
        return value_for(facts, tag, accession, end, prior)

    long_total, current_lt = get("LongTermDebt"), get("LongTermDebtCurrent")
    noncurrent = get("LongTermDebtNoncurrent")
    if noncurrent is None and long_total is not None:
        noncurrent = long_total - (current_lt or 0)
    if noncurrent is None:
        return None
    current = get("DebtCurrent")
    if current is None:
        current = sum(get(t) or 0 for t in ("LongTermDebtCurrent", "ShortTermBorrowings",
                                              "CommercialPaper"))
    return noncurrent + current


def liabilities(facts, accession, end, prior=False):
    value, tag = first_tag(facts, TAGS["total_liabilities"], accession, end, prior)
    if value is not None:
        return value, tag, "reported"
    total = value_for(facts, "LiabilitiesAndStockholdersEquity", accession, end, prior)
    equity, _ = first_tag(
        facts, ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                "StockholdersEquity"], accession, end, prior)
    if total is not None and equity is not None:
        return total - equity, "LiabilitiesAndStockholdersEquity-Equity", "derived"
    return None, None, None


def shares_on_cover(facts, accession):
    rows = [f for f in facts_of(facts, "EntityCommonStockSharesOutstanding", "dei")
            if f["accn"] == accession]
    if not rows:
        return None
    latest = max(r["end"] for r in rows)
    return sum(r["val"] for r in rows if r["end"] == latest)


def alternatives(facts, field, accession, end) -> str:
    found = []
    for tag in ALTERNATIVES.get(field, []):
        value = value_for(facts, tag, accession, end)
        if value is not None:
            found.append(f"{tag}={value}")
    return ";".join(found)


def truth_for_filing(facts: dict, accession: str, end: str) -> list[dict]:
    rows = []

    def add(field, value, prior, tag, kind="reported"):
        rows.append({"field": field, "value": value, "prior_value": prior, "tag": tag,
                     "kind": kind, "alternatives": alternatives(facts, field, accession, end)})

    for field, tags in TAGS.items():
        if field == "total_liabilities":
            continue
        value, tag = first_tag(facts, tags, accession, end)
        prior, _ = first_tag(facts, tags, accession, end, prior=True)
        add(field, value, prior, tag)
    value, tag, kind = liabilities(facts, accession, end)
    add("total_liabilities", value, liabilities(facts, accession, end, True)[0], tag, kind)
    debt = total_debt(facts, accession, end)
    add("total_debt", debt, total_debt(facts, accession, end, True),
        "LongTermDebt+DebtCurrent" if debt is not None else None,
        "derived" if debt is not None else "reported")
    add("shares_outstanding", shares_on_cover(facts, accession), None,
        "dei:EntityCommonStockSharesOutstanding")
    return rows


def build_truth() -> pd.DataFrame:
    filings = pd.read_csv(DATA / "filings.csv", dtype={"cik": str})
    out = []
    cache: dict[str, dict] = {}
    for _, f in filings.iterrows():
        cik = f["cik"]
        if cik not in cache:
            cache[cik] = load_facts(cik)
        for row in truth_for_filing(cache[cik], f["accession"], f["period_end"]):
            out.append({"ticker": f["ticker"], "fy": f["fy"], "accession": f["accession"],
                        "period_end": f["period_end"], **row})
    return pd.DataFrame(out)


def main() -> None:
    truth = build_truth()
    truth.to_csv(DATA / "xbrl_truth.csv", index=False)
    have = truth.groupby("field")["value"].apply(lambda s: s.notna().mean()).round(2)
    print(len(truth), "rows")
    print(have.to_string())


if __name__ == "__main__":
    main()
