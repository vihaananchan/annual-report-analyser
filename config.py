"""Settings shared by every step of the pipeline."""
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RAW = DATA / "raw"
FIGURES = ROOT / "writeup" / "figures"

load_dotenv(ROOT / ".env")

MODEL = "claude-haiku-4-5-20251001"
SEED = 20260601
PER_SECTOR = 10

SECTORS = [
    "Information Technology",
    "Health Care",
    "Industrials",
    "Consumer Staples",
    "Energy",
]

# Fiscal years are named by the calendar year in which the year ends.
TONE_YEARS = [2022, 2023, 2024]
INDEX_DATE = "2023-01-01"
BENCHMARK = "SPY"
