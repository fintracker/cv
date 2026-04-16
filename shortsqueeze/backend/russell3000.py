"""Russell 3000 ticker universe loader.

The Russell 3000 membership is not published via a stable free API, but iShares
publishes the IWV (Russell 3000 ETF) holdings as a CSV. We cache a copy locally.
"""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Optional

import requests

DATA_DIR = Path(__file__).parent.parent / "data"
CACHE_FILE = DATA_DIR / "russell3000.json"

IWV_HOLDINGS_URL = (
    "https://www.ishares.com/us/products/239714/ishares-russell-3000-etf/"
    "1467271812596.ajax?fileType=csv&fileName=IWV_holdings&dataType=fund"
)


def _parse_iwv_csv(text: str) -> list[dict]:
    """iShares CSVs have ~9 rows of header metadata before the real header row."""
    lines = text.splitlines()
    header_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Ticker,"):
            header_idx = i
            break
    if header_idx is None:
        return []

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])))
    out = []
    for row in reader:
        ticker = (row.get("Ticker") or "").strip()
        name = (row.get("Name") or "").strip()
        sector = (row.get("Sector") or "").strip()
        if not ticker or ticker in {"-", "CASH"}:
            continue
        if row.get("Asset Class", "").strip() and row["Asset Class"].strip() != "Equity":
            continue
        out.append({"ticker": ticker, "name": name, "sector": sector})
    return out


def fetch_and_cache() -> list[dict]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    resp = requests.get(IWV_HOLDINGS_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    tickers = _parse_iwv_csv(resp.text)
    if tickers:
        CACHE_FILE.write_text(json.dumps(tickers, indent=2))
    return tickers


def load_universe(force_refresh: bool = False) -> list[dict]:
    if not force_refresh and CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    try:
        return fetch_and_cache()
    except requests.RequestException:
        return _fallback_universe()


def _fallback_universe() -> list[dict]:
    """Small curated fallback if network fetch fails. Not a full Russell 3000."""
    return [
        {"ticker": "AAPL", "name": "Apple Inc", "sector": "Technology"},
        {"ticker": "MSFT", "name": "Microsoft Corp", "sector": "Technology"},
        {"ticker": "NVDA", "name": "NVIDIA Corp", "sector": "Technology"},
        {"ticker": "TSLA", "name": "Tesla Inc", "sector": "Consumer Discretionary"},
        {"ticker": "GME", "name": "GameStop Corp", "sector": "Consumer Discretionary"},
        {"ticker": "AMC", "name": "AMC Entertainment", "sector": "Communication Services"},
        {"ticker": "BBBY", "name": "Bed Bath & Beyond", "sector": "Consumer Discretionary"},
        {"ticker": "BYND", "name": "Beyond Meat", "sector": "Consumer Staples"},
        {"ticker": "CVNA", "name": "Carvana Co", "sector": "Consumer Discretionary"},
        {"ticker": "UPST", "name": "Upstart Holdings", "sector": "Financials"},
        {"ticker": "NKLA", "name": "Nikola Corp", "sector": "Industrials"},
        {"ticker": "PLTR", "name": "Palantir Technologies", "sector": "Technology"},
        {"ticker": "AMZN", "name": "Amazon.com Inc", "sector": "Consumer Discretionary"},
        {"ticker": "META", "name": "Meta Platforms", "sector": "Communication Services"},
        {"ticker": "GOOGL", "name": "Alphabet Inc", "sector": "Communication Services"},
    ]


def search(query: str, limit: int = 25) -> list[dict]:
    q = query.upper().strip()
    if not q:
        return []
    universe = load_universe()
    starts = [t for t in universe if t["ticker"].startswith(q)]
    contains = [t for t in universe if q in t["ticker"] and t not in starts]
    name_match = [
        t for t in universe
        if query.lower() in (t.get("name") or "").lower() and t not in starts and t not in contains
    ]
    return (starts + contains + name_match)[:limit]
