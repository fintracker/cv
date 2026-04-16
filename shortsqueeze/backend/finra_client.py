"""FINRA short interest data client.

Uses FINRA's public Query API to fetch equity short interest data.
Docs: https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files
      https://developer.finra.org/docs
"""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass
from typing import Optional

import requests

FINRA_BASE = "https://api.finra.org"
SHORT_INTEREST_DATASET = "/data/group/otcMarket/name/equityShortInterest"
DAILY_SHORT_VOLUME_DATASET = "/data/group/otcMarket/name/consolidatedShortVolume"


@dataclass
class ShortInterestRecord:
    settlement_date: str
    symbol: str
    current_short: int
    previous_short: int
    avg_daily_volume: float
    days_to_cover: float

    def to_dict(self) -> dict:
        return {
            "settlement_date": self.settlement_date,
            "symbol": self.symbol,
            "current_short": self.current_short,
            "previous_short": self.previous_short,
            "avg_daily_volume": self.avg_daily_volume,
            "days_to_cover": self.days_to_cover,
            "short_change": self.current_short - self.previous_short,
            "short_change_pct": (
                (self.current_short - self.previous_short) / self.previous_short * 100
                if self.previous_short
                else None
            ),
        }


class FinraClient:
    def __init__(self, client_id: Optional[str] = None, client_secret: Optional[str] = None):
        self.client_id = client_id or os.environ.get("FINRA_CLIENT_ID")
        self.client_secret = client_secret or os.environ.get("FINRA_CLIENT_SECRET")
        self._token: Optional[str] = None
        self._token_expiry: Optional[dt.datetime] = None

    def _auth_token(self) -> Optional[str]:
        """Fetch OAuth token. Returns None if no credentials (public endpoints still work)."""
        if not (self.client_id and self.client_secret):
            return None
        if self._token and self._token_expiry and dt.datetime.utcnow() < self._token_expiry:
            return self._token
        resp = requests.post(
            "https://ews.fip.finra.org/fip/rest/ews/oauth2/access_token",
            params={"grant_type": "client_credentials"},
            auth=(self.client_id, self.client_secret),
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        self._token_expiry = dt.datetime.utcnow() + dt.timedelta(seconds=data.get("expires_in", 3600) - 60)
        return self._token

    def _headers(self) -> dict:
        headers = {"Accept": "application/json"}
        token = self._auth_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def get_short_interest(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 500,
    ) -> list[ShortInterestRecord]:
        """Fetch bi-monthly equity short interest for a symbol.

        Returns records sorted by settlement_date ascending.
        """
        filters = [f"symbolCode={symbol.upper()}"]
        if start_date:
            filters.append(f"settlementDate>={start_date}")
        if end_date:
            filters.append(f"settlementDate<={end_date}")

        params = {
            "limit": limit,
            "compareFilters": ",".join(filters),
            "sortFields": "settlementDate",
        }
        url = f"{FINRA_BASE}{SHORT_INTEREST_DATASET}"
        resp = requests.get(url, params=params, headers=self._headers(), timeout=30)
        resp.raise_for_status()
        rows = resp.json() if resp.content else []

        records = []
        for r in rows:
            records.append(
                ShortInterestRecord(
                    settlement_date=r.get("settlementDate", ""),
                    symbol=r.get("symbolCode", symbol.upper()),
                    current_short=int(r.get("currentShortPositionQuantity") or 0),
                    previous_short=int(r.get("previousShortPositionQuantity") or 0),
                    avg_daily_volume=float(r.get("averageDailyVolumeQuantity") or 0),
                    days_to_cover=float(r.get("daysToCoverQuantity") or 0),
                )
            )
        records.sort(key=lambda x: x.settlement_date)
        return records

    def get_daily_short_volume(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 1000,
    ) -> list[dict]:
        """Fetch daily reported short volume from FINRA ADF/TRF tapes.

        This is different from short *interest*: it's the portion of daily
        reported trading volume executed as short sales on FINRA venues.
        """
        filters = [f"securitiesInformationProcessorSymbolIdentifier={symbol.upper()}"]
        if start_date:
            filters.append(f"tradeReportDate>={start_date}")
        if end_date:
            filters.append(f"tradeReportDate<={end_date}")

        params = {
            "limit": limit,
            "compareFilters": ",".join(filters),
            "sortFields": "tradeReportDate",
        }
        url = f"{FINRA_BASE}{DAILY_SHORT_VOLUME_DATASET}"
        resp = requests.get(url, params=params, headers=self._headers(), timeout=30)
        resp.raise_for_status()
        rows = resp.json() if resp.content else []

        out = []
        for r in rows:
            short_vol = int(r.get("shortParQuantity") or 0)
            total_vol = int(r.get("totalParQuantity") or 0)
            out.append(
                {
                    "date": r.get("tradeReportDate", ""),
                    "short_volume": short_vol,
                    "total_volume": total_vol,
                    "short_volume_ratio": (short_vol / total_vol) if total_vol else 0.0,
                }
            )
        out.sort(key=lambda x: x["date"])
        return out
