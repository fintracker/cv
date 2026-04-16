"""Short squeeze analysis: combine price, volume, and short interest.

Core idea: between two FINRA settlement dates, observe traded volume to
estimate whether short positions are likely to be expanding or covering.
High volume + rising price between reports => likely short covering (squeeze risk).
High volume + falling price => likely new short entries.
"""
from __future__ import annotations

from typing import Optional


def _parse_date(s: str) -> str:
    return s.split("T")[0] if "T" in s else s


def enrich_short_interest(
    short_records: list[dict],
    price_history: list[dict],
    shares_outstanding: Optional[int],
    float_shares: Optional[int],
) -> list[dict]:
    """For each short interest record, compute derived metrics using price data.

    Adds:
      - pct_of_float
      - pct_of_shares_outstanding
      - volume_since_prev_report: total volume between prev and current settlement
      - price_change_since_prev_pct
      - short_trend_signal: 'covering_likely' | 'shorting_likely' | 'neutral'
    """
    price_by_date = {p["date"]: p for p in price_history}
    dates_sorted = sorted(price_by_date.keys())

    def volume_between(start: str, end: str) -> tuple[int, Optional[float], Optional[float]]:
        """Return (total_volume, start_price, end_price) for (start, end] range."""
        total = 0
        start_price = None
        end_price = None
        for d in dates_sorted:
            if d > start and d <= end:
                total += price_by_date[d]["volume"]
                if start_price is None:
                    start_price = price_by_date[d]["open"]
                end_price = price_by_date[d]["close"]
        return total, start_price, end_price

    enriched = []
    for i, rec in enumerate(short_records):
        settlement = _parse_date(rec["settlement_date"])
        prev_settlement = (
            _parse_date(short_records[i - 1]["settlement_date"]) if i > 0 else None
        )

        pct_of_float = (
            rec["current_short"] / float_shares * 100
            if float_shares
            else None
        )
        pct_of_shares = (
            rec["current_short"] / shares_outstanding * 100
            if shares_outstanding
            else None
        )

        vol_between = None
        price_change_pct = None
        trend_signal = "neutral"
        if prev_settlement:
            vol, start_p, end_p = volume_between(prev_settlement, settlement)
            vol_between = vol
            if start_p and end_p:
                price_change_pct = (end_p - start_p) / start_p * 100
                short_change = rec["current_short"] - rec["previous_short"]
                if price_change_pct > 3 and short_change > 0:
                    trend_signal = "squeeze_building"
                elif price_change_pct > 3 and short_change < 0:
                    trend_signal = "covering_likely"
                elif price_change_pct < -3 and short_change > 0:
                    trend_signal = "shorting_likely"
                elif price_change_pct < -3 and short_change < 0:
                    trend_signal = "capitulation_likely"

        enriched.append(
            {
                **rec,
                "pct_of_float": pct_of_float,
                "pct_of_shares_outstanding": pct_of_shares,
                "volume_since_prev_report": vol_between,
                "price_change_since_prev_pct": price_change_pct,
                "short_trend_signal": trend_signal,
            }
        )
    return enriched


def predict_next_short_interest(
    enriched_records: list[dict],
    price_history: list[dict],
) -> dict:
    """Using volume and price action since last settlement, predict direction
    of the next FINRA short interest report.
    """
    if not enriched_records or not price_history:
        return {"prediction": "insufficient_data"}

    last = enriched_records[-1]
    last_settlement = _parse_date(last["settlement_date"])

    recent = [p for p in price_history if p["date"] > last_settlement]
    if not recent:
        return {"prediction": "no_data_since_last_report", "last_settlement": last_settlement}

    total_recent_volume = sum(p["volume"] for p in recent)
    start_price = recent[0]["open"]
    end_price = recent[-1]["close"]
    price_change_pct = (end_price - start_price) / start_price * 100

    avg_daily_vol = last.get("avg_daily_volume") or (total_recent_volume / max(len(recent), 1))
    recent_daily_vol = total_recent_volume / max(len(recent), 1)
    volume_intensity = recent_daily_vol / avg_daily_vol if avg_daily_vol else 1.0

    if price_change_pct > 5 and volume_intensity > 1.3:
        direction = "likely_lower"
        reason = "strong price rally on elevated volume suggests short covering"
    elif price_change_pct < -5 and volume_intensity > 1.3:
        direction = "likely_higher"
        reason = "price decline on elevated volume suggests new short entries"
    elif abs(price_change_pct) < 2:
        direction = "likely_flat"
        reason = "price movement minimal, short interest probably unchanged"
    else:
        direction = "uncertain"
        reason = "signals mixed"

    return {
        "prediction": direction,
        "reason": reason,
        "days_since_last_report": len(recent),
        "total_volume_since_report": total_recent_volume,
        "avg_daily_volume_since_report": recent_daily_vol,
        "volume_intensity_vs_baseline": volume_intensity,
        "price_change_pct_since_report": price_change_pct,
        "last_settlement_date": last_settlement,
        "last_short_interest": last["current_short"],
    }
