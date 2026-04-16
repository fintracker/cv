"""Price & volume client using yfinance."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Optional

import yfinance as yf

log = logging.getLogger(__name__)


def get_price_history(
    symbol: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[dict]:
    """Return daily OHLCV plus pct change for the symbol.

    Returns empty list on failure (e.g. rate limiting, network blocks).
    """
    end = end_date or dt.date.today().isoformat()
    start = start_date or (dt.date.today() - dt.timedelta(days=365 * 3)).isoformat()
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(start=start, end=end)
    except Exception as e:
        log.warning("yfinance history failed for %s: %s", symbol, e)
        return []
    if hist is None or hist.empty:
        return []

    hist = hist.reset_index()
    # Date may be timezone-aware; normalise to plain date string
    hist["_date_str"] = hist["Date"].dt.strftime("%Y-%m-%d")
    hist["pct_change"] = hist["Close"].pct_change() * 100

    out = []
    for _, row in hist.iterrows():
        out.append(
            {
                "date": row["_date_str"],
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "volume": int(row["Volume"]),
                "pct_change": (
                    float(row["pct_change"]) if row["pct_change"] == row["pct_change"] else 0.0
                ),
            }
        )
    return out


def get_ticker_info(symbol: str) -> dict:
    """Return key info: shares outstanding, float, market cap, sector.

    Falls back to a minimal dict if yfinance is unreachable.
    """
    info: dict = {}
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info or {}
    except Exception as e:
        log.warning("yfinance info failed for %s: %s", symbol, e)
    return {
        "symbol": symbol.upper(),
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "market_cap": info.get("marketCap"),
        "shares_outstanding": info.get("sharesOutstanding"),
        "float_shares": info.get("floatShares"),
        "short_ratio": info.get("shortRatio"),
        "short_percent_of_float": info.get("shortPercentOfFloat"),
        "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
    }
