# Short Squeeze Analyzer

A financial analysis tool for assessing short squeeze potential on Russell 3000
equities. Combines FINRA bi-monthly short interest reports with daily price &
volume data to surface the key signals.

## What it shows

For any Russell 3000 ticker and user-selected date range:

1. **Trading volume** — daily bars alongside price close
2. **Daily price change %** — positive/negative bars
3. **Short interest snapshot** — per FINRA report: current short, previous short,
   delta, average daily volume, days-to-cover
4. **% of shares shorted** — both vs float and vs shares outstanding
5. **% change vs prior report**
6. **Inter-report volume** — total traded volume between two FINRA settlement
   dates, with a heuristic signal:
   - `squeeze_building` — price up, short interest still rising
   - `covering_likely` — price up, short interest falling (covering)
   - `shorting_likely` — price down, short interest rising
   - `capitulation_likely` — price down, short interest falling
7. **Next-report prediction** — using volume intensity and price action since
   the most recent settlement, predicts whether the next short interest print
   will be higher, lower, or flat

## Data sources

- **FINRA Query API** (`api.finra.org`) — bi-monthly equity short interest
  (`equityShortInterest` dataset) and daily consolidated short volume
- **yfinance** — daily OHLCV, shares outstanding, float
- **iShares IWV holdings CSV** — Russell 3000 universe (cached locally)

## Running locally

```bash
cd shortsqueeze/backend
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in a browser.

## FINRA auth

The public Query API endpoints for short interest generally work without auth,
but for heavier use you can register a FINRA OAuth client and set:

```bash
export FINRA_CLIENT_ID=...
export FINRA_CLIENT_SECRET=...
```

## Caveats

- FINRA short interest is reported **bi-monthly** (mid-month and end-of-month
  settlement), published ~8 business days after settlement. Granularity is
  inherently limited.
- `yfinance` is an unofficial Yahoo Finance scraper — occasional rate limiting
  or schema drift is possible.
- The "prediction" signals are simple heuristics based on volume & price,
  not a calibrated statistical model. Treat as qualitative input, not advice.
