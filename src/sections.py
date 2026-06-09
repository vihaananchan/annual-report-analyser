"""Turn a filing's HTML into text and cut out the parts the pipeline needs.

Three parts per filing:
  cover       the first page, which states the shares outstanding
  statements  windows around the balance sheet, income statement and cash flow statement
  mdna        Item 7, used only for the tone score
"""
import json
import re

import pandas as pd
from lxml import etree, html

from config import DATA, RAW
from src.download import raw_path

TEXT_DIR = RAW / "text"
SECTION_DIR = RAW / "sections"
BLOCK_TAGS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
COVER_CHARS = 8500
WINDOW_CHARS = 10000
PARAGRAPH = 600  # a line this long is prose, so the table has ended


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("\u200b", "")).strip()


def html_to_text(raw: bytes) -> str:
    """Flatten HTML to lines. Table rows become one line with cells split by ' | '."""
    parser = html.HTMLParser(encoding="utf-8", huge_tree=True)
    root = html.fromstring(raw, parser=parser)
    for bad in root.xpath("//*[local-name()='header'] | //script | //style"):
        bad.getparent().remove(bad)
    for hidden in root.xpath("//*[contains(translate(@style,' ',''),'display:none')]"):
        hidden.getparent().remove(hidden)

    lines: list[str] = []
    buf: list[str] = []

    def flush():
        text = clean("".join(buf))
        buf.clear()
        if text:
            lines.append(text)

    def walk(node):
        tag = node.tag if isinstance(node.tag, str) else ""
        tag = tag.split(":")[-1].lower()
        if tag == "tr":
            flush()
            cells = []
            for cell in node:
                text = clean(cell.text_content())
                if text:
                    cells.append(text)
            row = " | ".join(cells)
            row = re.sub(r"\$ \| ", "$", row)
            row = re.sub(r" \| \)", ")", row)
            row = re.sub(r" \| %", "%", row)
            if row:
                lines.append(row)
            return
        if tag in BLOCK_TAGS:
            flush()
        if node.text and not isinstance(node, etree._Comment):
            buf.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                buf.append(child.tail)
        if tag in BLOCK_TAGS:
            flush()

    walk(root)
    flush()
    return "\n".join(lines)


def load_text(ticker: str, fy: int) -> str:
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    cache = TEXT_DIR / f"{ticker}_{fy}.txt"
    if not cache.exists():
        cache.write_text(html_to_text(raw_path(ticker, fy).read_bytes()))
    return cache.read_text()


def cover_page(lines: list[str]) -> str:
    return "\n".join(lines)[:COVER_CHARS]


NUMBER = re.compile(r"\d")
UNIT_HINT = re.compile(r"in\s+(millions|thousands|billions)|\$\s*(millions|thousands)", re.I)

STATEMENTS = {
    "balance_sheet": {
        "title": re.compile(r"balance\s+sheets?|statements?\s+of\s+(consolidated\s+)?financial\s+"
                            r"(position|condition)", re.I),
        "check": [re.compile(r"current\s+assets|total\s+.*assets", re.I),
                  re.compile(r"liabilit", re.I)],
        "strong": re.compile(r"^total\s+assets", re.I),
        "limit": 130,
    },
    "income_statement": {
        "title": re.compile(r"statements?\s+of\s+(consolidated\s+)?(comprehensive\s+)?"
                            r"(operations|income|earnings|loss)|income\s+statements?", re.I),
        "check": [re.compile(r"net\s+(income|earnings|loss|\(loss\))|before\s+income\s+tax", re.I)],
        "strong": re.compile(r"^net\s+(income|earnings)|^income\s+before", re.I),
        "limit": 80,
    },
    "cash_flow": {
        "title": re.compile(r"cash\s+flows?", re.I),
        "check": [re.compile(r"operat", re.I)],
        "strong": re.compile(r"^net\s+cash.*operating", re.I),
        "limit": 120,
    },
}
OTHER_TITLE = re.compile(
    r"statements?\s+of\s+(consolidated\s+)?(comprehensive|stockholders|shareholders|changes|"
    r"equity|cash|operations|income|earnings|financial)|balance\s+sheets?|income\s+statements?",
    re.I)
NOTES_LINE = re.compile(
    r"^(see\s+|the\s+)?(accompanying\s+)?notes?\s+(to|are)|^see\s+accompanying|"
    r"^the\s+accompanying\s+notes", re.I)


PAGE_NUMBER = re.compile(r"\|\s*([A-Z]-)?\d+\s*$")
PAGE_ONLY = re.compile(r"^\s*([A-Z]-)?\d+\s*$")
NUMBER_ONLY = re.compile(r"^[\(\$\s]*[\d,.]+[\)\s%]*$")


def is_row(line: str) -> bool:
    return " | " in line and bool(NUMBER.search(line))


def looks_tabular(line: str) -> bool:
    """A table row, or a lone figure (a few filings put every table cell on its own line)."""
    return is_row(line) or bool(NUMBER_ONLY.search(line))


def is_title(line: str, pattern: re.Pattern) -> bool:
    """A short heading. A row such as 'Consolidated Statement of Income | Phillips 66' counts."""
    head, _, rest = line.partition(" | ")
    if re.search(r"[\d,.]{3,}|\$", rest) or PAGE_ONLY.search(rest):
        return False
    short = len(head) < 110 and len(head.split()) <= 14
    return short and not head.endswith((".", ":")) and bool(pattern.search(head))


SUMMARY_WORDS = re.compile(
    r"summar|certain|selected|condensed|pro\s*forma|parent|segment|^note\b|\bfor\s+(the|each)\b",
    re.I)
FORMAL = re.compile(r"consolidated|^(balance\s+sheets?|statements?\s+of)", re.I)


def formal_title(line: str, pattern: re.Pattern) -> bool:
    """A statement heading, not a sub-heading of an MD&A table such as 'Cash flows'."""
    if not is_title(line, pattern) or SUMMARY_WORDS.search(line):
        return False
    return bool(FORMAL.search(line)) or line.isupper()


def same_title(a: str, b: str) -> bool:
    def norm(text: str) -> str:
        return re.sub(r"[^a-z]", "", text.lower().replace("continued", ""))

    return norm(a.partition(" | ")[0]) == norm(b.partition(" | ")[0])


def find_statement(lines: list[str], spec: dict) -> list[str] | None:
    """The best table under a statement heading.

    A table that holds the statement's signature row (such as total assets) beats one that
    does not. After that, the table with more rows wins.
    """
    best: list[str] | None = None
    best_score = (False, 0)
    for i, line in enumerate(lines):
        if not formal_title(line, spec["title"]):
            continue
        if sum(looks_tabular(x) for x in lines[i + 1 : i + 61]) < 8:
            continue
        end = min(len(lines), i + spec["limit"])
        for j in range(i + 6, end):
            if NOTES_LINE.search(lines[j]):
                if any(same_title(x, line) for x in lines[j + 1 : j + 8]):
                    continue  # the same statement carries on, on the next page
                end = j + 1
                break
            if len(lines[j]) > PARAGRAPH and j > i + 12:
                end = j
                break
            if is_title(lines[j], OTHER_TITLE) and not is_title(lines[j], spec["title"]):
                end = j
                break
        window = lines[i:end]
        if not all(any(c.search(x) for x in window) for c in spec["check"]):
            continue
        rows = sum(looks_tabular(x) for x in window)
        score = (any(spec["strong"].search(x) for x in window), rows)
        if score > best_score:
            best, best_score = window, score
            notes = [ln for ln in lines[max(0, i - 4) : i] if UNIT_HINT.search(ln)]
            best = notes + window
    return best


ITEM7 = re.compile(r"^item\s*7\s*([.:\u2014\u2013|\-]|$)", re.I)
MDNA_TITLE = re.compile(r"^management.s\s+discussion\s+and\s+analysis", re.I)
MDNA_END = re.compile(
    r"^(item\s*(7a|8)\s*([.:\u2014\u2013|\-]|$)|quantitative\s+and\s+qualitative\s+disclosures?"
    r"\s+about\s+market\s+risk|report\s+of\s+independent\s+registered|"
    r"(consolidated\s+)?(statements?\s+of\s+(consolidated\s+)?(income|operations|earnings|cash)|"
    r"balance\s+sheets?)$)", re.I)
MAX_MDNA_WORDS = 40000
MIN_MDNA = 1500




def mdna(lines: list[str]) -> list[str] | None:
    """Item 7 up to the next Item 7A or Item 8 heading.

    Several lines can look like a start (contents page, cross references, page headers).
    Rows that end in a page number belong to a contents list and are ignored. For each end
    marker the latest real 'Item 7' heading with enough text wins. Filings that only repeat an
    MD&A page header fall back to the earliest header.
    """
    def heading(i: int, pattern: re.Pattern) -> bool:
        return len(lines[i]) < 400 and not PAGE_NUMBER.search(lines[i]) and bool(
            pattern.search(lines[i]))

    ends = [i for i in range(len(lines)) if heading(i, MDNA_END)]
    starts = [i for i in range(len(lines)) if heading(i, ITEM7) or heading(i, MDNA_TITLE)]
    by_end: dict[int, list[int]] = {}
    for start in starts:
        end = next((e for e in ends if e > start), None)
        if end is not None:
            by_end.setdefault(end, []).append(start)
    best: list[str] = []
    for end, group in by_end.items():
        item7 = [i for i in group if ITEM7.search(lines[i]) and words(lines[i:end]) >= MIN_MDNA]
        span = lines[(item7[-1] if item7 else group[0]) : end]
        if words(best) < words(span) <= MAX_MDNA_WORDS:
            best = span
    return best or None


def words(lines: list[str] | None) -> int:
    return sum(len(ln.split()) for ln in lines or [])


def cut(ticker: str, fy: int) -> dict:
    lines = load_text(ticker, fy).split("\n")
    parts = {name: find_statement(lines, spec) for name, spec in STATEMENTS.items()}
    md = mdna(lines)
    out = {
        "cover": cover_page(lines),
        **{k: "\n".join(v)[:WINDOW_CHARS] if v else "" for k, v in parts.items()},
        "mdna": "\n".join(md) if md else "",
    }
    return out


def main() -> None:
    SECTION_DIR.mkdir(parents=True, exist_ok=True)
    filings = pd.read_csv(DATA / "filings.csv")
    rows = []
    for _, f in filings.iterrows():
        sec = cut(f["ticker"], f["fy"])
        (SECTION_DIR / f"{f['ticker']}_{f['fy']}.json").write_text(json.dumps(sec))
        rows.append({
            "ticker": f["ticker"],
            "fy": f["fy"],
            "text_words": len(load_text(f["ticker"], f["fy"]).split()),
            "balance_sheet_chars": len(sec["balance_sheet"]),
            "income_statement_chars": len(sec["income_statement"]),
            "cash_flow_chars": len(sec["cash_flow"]),
            "mdna_words": len(sec["mdna"].split()),
        })
    table = pd.DataFrame(rows)
    table.to_csv(DATA / "sections.csv", index=False)
    char_cols = ["balance_sheet_chars", "income_statement_chars", "cash_flow_chars"]
    missing = table[(table[char_cols] == 0).any(axis=1) | (table["mdna_words"] < 1500)]
    print(len(table), "filings,", len(missing), "with a missing or short part")
    print(missing.to_string(index=False))


if __name__ == "__main__":
    main()
