# Annual report analyser

This project looks at how far a language model can be trusted to read annual reports. It takes 10-K filings from 50 US companies, asks Claude Haiku 4.5 to pull twelve key figures out of the financial statements, and checks every figure against the XBRL data that the companies file with the SEC. The same reports are then used for a second question. Do companies whose annual reports sound more positive do better over the following year?

The sample is 50 S&P 500 companies in five sectors, with three fiscal years each (2022 to 2024), so 150 reports. There is a five-page write-up in [`writeup/writeup.pdf`](writeup/writeup.pdf) and a Streamlit dashboard for looking through the results.

## Results

Every number below comes from the CSV files in `data/`.

**Extraction accuracy.** XBRL could confirm 1,597 of the extracted figures, and 1,496 of those were correct. That is 93.7%, with a 95% interval of 92.4% to 94.8%, and 95.5% of figures are within 1% of the official value. A figure counts as correct when it is within half of the last digit the report prints, or within 0.1% of the XBRL value, whichever is larger.

| Figure | Checked | Correct | Accuracy |
|---|---:|---:|---:|
| Equity | 142 | 142 | 100.0% |
| Total assets | 150 | 150 | 100.0% |
| Operating cash flow | 150 | 149 | 99.3% |
| Total liabilities | 150 | 149 | 99.3% |
| Cash | 133 | 131 | 98.5% |
| Net income | 141 | 138 | 97.9% |
| Operating income | 129 | 126 | 97.7% |
| Capex | 138 | 133 | 96.4% |
| Revenue | 150 | 137 | 91.3% |
| Gross profit | 54 | 46 | 85.2% |
| Shares outstanding | 138 | 111 | 80.4% |
| Total debt | 122 | 84 | 68.8% |

Most of the 101 wrong figures are not really misreadings. They come from the model and the official figure defining the same thing in different ways. Debt is added up from several XBRL tags and can be read more than one way. For shares outstanding the model often took the balance sheet count instead of the cover page count, though 96.4% are still within 1%. Some revenue "errors" are cases where XBRL holds a larger revenue figure than the one printed on the income statement. The write-up goes through each cause.

The first full run scored 90.9%. Looking at where the model had returned nothing showed that the text-cutting rules picked the wrong table in some filings. The rules were fixed and everything was run twice more, which gave 92.5% and then 93.7%. The model, prompt and checking rules did not change between runs, but the cutting rules were tuned on the data that is measured, so the headline is probably a bit optimistic. The three totals are in `data/accuracy_runs.csv`.

**Tone and performance.** Tone is the Loughran and McDonald net tone of each report's management discussion (MD&A), measured against other firms in the same sector and year. Each year the most positive fifth of firms is compared with the least positive fifth.

| Outcome (pooled, 30 firms against 30) | Positive | Negative | Gap | 95% interval | p |
|---|---:|---:|---:|---|---:|
| 12-month return minus SPY | -13.8% | -9.8% | -4.0 pp | -17.5 to +9.6 | 0.56 |
| Next-year revenue growth | 4.7% | 4.0% | +0.8 pp | -7.5 to +9.0 | 0.85 |

There is no sign of a link. A regression on all 150 reports, with year and sector effects and errors clustered by company, agrees (one standard deviation of tone goes with -0.8 points of return, p = 0.67). The sample is too small to rule out a modest effect. With 30 firms per group, only a gap of about 19 points in returns would be found 80% of the time.

**Model against word list.** The same model was also asked to rate the tone of 20 MD&As, with company names and years removed. Its ratings and the word-list scores show no agreement (Spearman correlation -0.03, bootstrap 95% interval -0.55 to +0.49, n = 20).

**Cost.** About $2.70 in model fees for the whole project, including three full extraction runs through the Message Batches API.

## How to run

You need Python 3.11 or newer. The pinned versions in `requirements.txt` were installed on Python 3.14.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env` with an Anthropic API key and a `SEC_USER_AGENT`. The SEC asks every automated client to identify itself, so use a name and an email address, for example `"Your Name your.email@example.com"`.

The steps run in this order. Raw filings, prices and model responses are cached in `data/raw/`, which is not in the repository, so a fresh clone downloads everything again.

```
python -m src.universe          # pick the sample
python -m src.download          # 10-K filings from EDGAR
python -m src.sections          # cut out cover page, statements and MD&A
python -m src.extract --batch   # send all reports to the Batches API
python -m src.extract --collect # wait for results, write data/extracted.csv
python -m src.xbrl              # official figures and revenue growth
python -m src.accuracy          # accuracy tables and error labels
python -m src.tone              # Loughran and McDonald tone scores
python -m src.returns           # 12-month returns against SPY
python -m src.analysis          # tests of tone against performance
python -m src.llm_tone          # model ratings on 20 reports
python -m src.report            # figures, tables and numbers for the write-up
```

Then:

```
streamlit run app/dashboard.py          # the dashboard
cd writeup && tectonic writeup.tex      # the write-up
```

Re-running gives close but not identical results. Yahoo Finance can adjust past prices, and the model may answer slightly differently.

The model cost and the run history (`data/cost_summary.csv`, `data/accuracy_runs.csv`) come from the original runs. `src.report` reads the cost log and the prices from the cache in `data/raw/`, so it only works after the earlier steps have been run on the same machine, and the cost it writes then reflects the new runs.

The write-up is built with [tectonic](https://tectonic-typesetting.github.io), which can be installed with `brew install tectonic` on macOS.

## What is in the repository

```
config.py            model name, seed, paths
src/                 one module per step (see above)
app/                 Streamlit dashboard and its chart theme
.streamlit/          Streamlit theme (light and dark)
data/                results as CSV (no raw filings, prices or dictionary)
writeup/             LaTeX source, figures, tables and the PDF
```

The main outputs are `data/extracted.csv` (the twelve figures for each report), `data/accuracy.csv` (each figure against XBRL, with an error label), `data/tone.csv` and `data/panel.csv` (tone, returns and growth for each report).

## Data sources and licences

- **SEC EDGAR** filings and XBRL company facts. Public data. Requests are capped at about 6 a second, under the SEC limit of 10, and carry a User-Agent from `.env`.
- **S&P 500 membership** from [fja05680/sp500](https://github.com/fja05680/sp500), MIT licence. Only the derived company list is committed.
- **Loughran and McDonald Master Dictionary** from [sraf.nd.edu](https://sraf.nd.edu/loughranmcdonald-master-dictionary/). Free for academic research and not redistributed here. `src/tone.py` downloads it at run time. Commercial use needs a licence from the authors.
- **Yahoo Finance** prices through `yfinance`, for personal and research use. Raw prices are not committed. `data/returns.csv` holds only the derived returns.
- **Fonts** in `app/static/fonts` (Inter, JetBrains Mono) and `writeup/fonts` (Source Serif 4) are under the SIL Open Font License. The licence texts sit next to the files.
- **Model.** Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) through the Anthropic API.

## Limitations

The sample is small. Fifty companies over three years cannot find a modest tone effect, the same firms appear in all three years, and the sign of the effect changed from year to year. Sector labels come from today's index list, so companies that left the S&P 500 after January 2023 could not be drawn, and a company needed three consecutive 10-Ks to be included.

The benchmark is SPY, which is weighted by size and was lifted by large technology firms that are not in this sample. The sample lags it by 11.7 points on average, and the reason was not tested. The word-list score does not adjust for negation, and the MD&A is cut out by rules that can be off by a section.

Some of the "errors" are arguments about definitions, since debt and revenue in the XBRL truth involve tag choices made here. The check that assets equal liabilities plus equity flagged 31 reports and none of them had a wrong figure. Non-controlling interests, which are not among the twelve figures, probably explain the false alarms, but each case was not checked. Only one model was tested.
