"""Read key figures from the statement text with Claude Haiku and structured output.

The model only sees text cut out of the filing (see sections.py). It never sees the
XBRL data, which is what the figures are checked against later.

    python -m src.extract --test        five reports, one request each
    python -m src.extract --batch       submit all reports to the Message Batches API
    python -m src.extract --collect     fetch finished batch results and write the table
"""
import argparse
import json
import time

import anthropic
import pandas as pd

from config import DATA, MODEL, RAW
from src.sections import SECTION_DIR

EXTRACT_DIR = RAW / "extract"
COST_LOG = RAW / "cost_log.csv"
BATCH_FILE = RAW / "batch_id.txt"

# Claude Haiku 4.5 list prices in US dollars per million tokens. Batch calls cost half.
PRICE_IN, PRICE_OUT, BATCH_DISCOUNT = 1.0, 5.0, 0.5

SCALE = {"ones": 1, "thousands": 1e3, "millions": 1e6, "billions": 1e9}

FIELDS = {
    "revenue": "Total revenue or net sales for the latest fiscal year.",
    "gross_profit": "Gross profit (gross margin) if the income statement prints it, else null. "
                    "Do not work it out yourself.",
    "operating_income": "Operating income or loss as printed, else null.",
    "net_income": "Net income or loss attributable to the company's own shareholders, after "
                  "non-controlling interests.",
    "total_assets": "Total assets at the latest year end.",
    "total_liabilities": "Total liabilities at the latest year end. If it is not printed, work it "
                         "out as total liabilities and equity minus total equity including any "
                         "non-controlling interests, and say so in source_quote.",
    "equity": "Total stockholders' or shareholders' equity attributable to the company, excluding "
              "non-controlling interests. This can be negative.",
    "cash": "Cash and cash equivalents at the latest year end. Exclude restricted cash and "
            "separate short-term investments unless they are in the same line.",
    "total_debt": "All interest-bearing borrowings on the balance sheet added together: short-term "
                  "borrowings, commercial paper, current portion of long-term debt and long-term "
                  "debt. Exclude operating lease liabilities. Null if the company has none shown.",
    "operating_cash_flow": "Net cash provided by (used in) operating activities, latest year.",
    "capex": "Cash paid for purchases of property, plant and equipment (capital expenditure), "
             "latest year, as a positive number.",
    "shares_outstanding": "Number of shares of common stock outstanding on the cover page. If "
                          "there are several classes, add them together.",
}

SYSTEM = (
    "You extract figures from the text of a US company annual report (Form 10-K). "
    "Use only the text you are given. Use the most recent fiscal year column. "
    "For every figure, give the number exactly as printed with no scaling, the unit scale "
    "stated for that table (ones, thousands, millions or billions) and a short source quote "
    "of the line it came from. Write a negative number with a minus sign. "
    "If a figure is not in the text, set value to null and explain in source_quote."
)


def field_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "value": {"anyOf": [{"type": "number"}, {"type": "null"}]},
            "unit_scale": {"type": "string", "enum": list(SCALE)},
            "source_quote": {"type": "string"},
        },
        "required": ["value", "unit_scale", "source_quote"],
        "additionalProperties": False,
    }


SCHEMA = {
    "type": "object",
    "properties": {name: field_schema() for name in FIELDS},
    "required": list(FIELDS),
    "additionalProperties": False,
}


def build_prompt(sections: dict) -> str:
    guide = "\n".join(f"- {name}: {text}" for name, text in FIELDS.items())
    return (
        f"Extract these figures.\n{guide}\n\n"
        f"<cover_page>\n{sections['cover']}\n</cover_page>\n\n"
        f"<balance_sheet>\n{sections['balance_sheet']}\n</balance_sheet>\n\n"
        f"<income_statement>\n{sections['income_statement']}\n</income_statement>\n\n"
        f"<cash_flow_statement>\n{sections['cash_flow']}\n</cash_flow_statement>"
    )


def request_params(sections: dict) -> dict:
    return {
        "model": MODEL,
        "max_tokens": 2500,
        "temperature": 0,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": build_prompt(sections)}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }


def load_sections(ticker: str, fy: int) -> dict:
    return json.loads((SECTION_DIR / f"{ticker}_{fy}.json").read_text())


def log_cost(key: str, usage, batch: bool) -> float:
    rate = BATCH_DISCOUNT if batch else 1.0
    cost = (usage.input_tokens * PRICE_IN + usage.output_tokens * PRICE_OUT) / 1e6 * rate
    new = not COST_LOG.exists()
    with COST_LOG.open("a") as fh:
        if new:
            fh.write("key,input_tokens,output_tokens,batch,usd\n")
        fh.write(f"{key},{usage.input_tokens},{usage.output_tokens},{int(batch)},{cost:.5f}\n")
    return cost


def store(key: str, message, batch: bool) -> None:
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    text = next(b.text for b in message.content if b.type == "text")
    (EXTRACT_DIR / f"{key}.json").write_text(text)
    log_cost(key, message.usage, batch)


def total_cost() -> float:
    return float(pd.read_csv(COST_LOG)["usd"].sum()) if COST_LOG.exists() else 0.0


TEST_SET = ["ADBE_2023", "WMT_2023", "BA_2023", "XOM_2023", "GIS_2023"]


def run_test(keys: list[str]) -> None:
    client = anthropic.Anthropic()
    for key in keys:
        ticker, fy = key.split("_")
        message = client.messages.create(**request_params(load_sections(ticker, int(fy))))
        store(key, message, batch=False)
        print(key, message.usage.input_tokens, message.usage.output_tokens, message.stop_reason)
    print(f"spent so far ${total_cost():.3f}")


def submit_batch() -> None:
    client = anthropic.Anthropic()
    filings = pd.read_csv(DATA / "filings.csv")
    requests = []
    for _, f in filings.iterrows():
        key = f"{f['ticker']}_{f['fy']}"
        if (EXTRACT_DIR / f"{key}.json").exists():
            continue
        requests.append({"custom_id": key, "params": request_params(load_sections(
            f["ticker"], int(f["fy"])))})
    batch = client.messages.batches.create(requests=requests)
    BATCH_FILE.write_text(batch.id)
    print(f"submitted {len(requests)} requests, batch {batch.id}")


def collect_batch() -> None:
    client = anthropic.Anthropic()
    batch_id = BATCH_FILE.read_text().strip()
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        if batch.processing_status == "ended":
            break
        print("waiting", batch.request_counts)
        time.sleep(60)
    failed = []
    for item in client.messages.batches.results(batch_id):
        if item.result.type == "succeeded":
            store(item.custom_id, item.result.message, batch=True)
        else:
            failed.append((item.custom_id, item.result.type))
    print(f"stored results, {len(failed)} failed {failed}")
    print(f"spent so far ${total_cost():.3f}")


def to_table() -> pd.DataFrame:
    """One row per filing. Values are converted to dollars (or shares) using the stated scale."""
    filings = pd.read_csv(DATA / "filings.csv")
    rows = []
    for _, f in filings.iterrows():
        path = EXTRACT_DIR / f"{f['ticker']}_{f['fy']}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        row = {"ticker": f["ticker"], "fy": f["fy"], "accession": f["accession"],
               "period_end": f["period_end"]}
        for name in FIELDS:
            item = data[name]
            value = item["value"]
            row[name] = None if value is None else value * SCALE[item["unit_scale"]]
            row[f"{name}_scale"] = item["unit_scale"]
        rows.append(row)
    return pd.DataFrame(rows)


def add_checks(table: pd.DataFrame) -> pd.DataFrame:
    """Balance sheet identity: assets should equal liabilities plus equity within 0.5%."""
    gap = (table["total_assets"] - table["total_liabilities"] - table["equity"]).abs()
    table["balance_gap_pct"] = (gap / table["total_assets"].abs() * 100).round(3)
    table["balance_ok"] = table["balance_gap_pct"] <= 0.5
    return table


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--batch", action="store_true")
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--keys", nargs="*")
    args = parser.parse_args()
    if args.test:
        run_test(args.keys or TEST_SET)
    if args.batch:
        submit_batch()
    if args.collect:
        collect_batch()
    if args.test or args.collect:
        table = add_checks(to_table())
        table.to_csv(DATA / "extracted.csv", index=False)
        print(len(table), "reports in extracted.csv")


if __name__ == "__main__":
    main()
