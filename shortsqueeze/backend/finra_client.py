"""FINRA short interest data client.

Uses FINRA's public Query API to fetch equity short interest data.
Docs: https://developer.finra.org/docs
"""
from __future__ import annotations

import datetime as dt
import logging
import os
from dataclasses import dataclass
from typing import Optional

import requests

log = logging.getLogger(__name__)

FINRA_BASE = "https://api.finra.org"
SHORT_INTEREST_PATH = "/data/group/otcMarket/name/equityShortInterest"
DAILY_SHORT_VOLUME_PATH = "/data/group/otcMarket/name/consolidatedShortVolume"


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
        """Fetch OAuth token. Returns None if no credentials configured."""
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
        self._token_expiry = dt.datetime.utcnow() + dt.timedelta(
            seconds=data.get("expires_in", 3600) - 60
        )
        return self._token

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        token = self._auth_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _post(self, path: str, body: dict) -> list[dict]:
        """POST to FINRA Query API and return JSON rows."""
        url = f"{FINRA_BASE}{path}"
        log.debug("FINRA POST %s body=%s", url, body)
        resp = requests.post(url, json=body, headers=self._headers(), timeout=30)
        if not resp.ok:
            log.error("FINRA error %s: %s", resp.status_code, resp.text[:500])
        resp.raise_for_status()
        return resp.json() if resp.content else []

    def get_short_interest(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 500,
    ) -> list[ShortInterestRecord]:
        """Fetch bi-monthly equity short interest for a symbol, sorted ascending."""
        body: dict = {
            "limit": limit,
            "compareFilters": [
                {
                    "compareType": "EQUAL",
                    "fieldName": "symbolCode",
                    "fieldValue": symbol.upper(),
                }
            ],
            "sortFields": [{"fieldName": "settlementDate", "sortType": "ASC"}],
        }

        if start_date or end_date:
            date_filter: dict = {"fieldName": "settlementDate"}
            if start_date:
                date_filter["startDate"] = start_date
            if end_date:
                date_filter["endDate"] = end_date
            body["dateRangeFilters"] = [date_filter]

        rows = self._post(SHORT_INTEREST_PATH, body)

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
        return records

    def get_daily_short_volume(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 1000,
    ) -> list[dict]:
        """Fetch daily consolidated short sale volume from FINRA ADF/TRF tapes."""
        body: dict = {
            "limit": limit,
            "compareFilters": [
                {
                    "compareType": "EQUAL",
                    "fieldName": "securitiesInformationProcessorSymbolIdentifier",
                    "fieldValue": symbol.upper(),
                }
            ],
            "sortFields": [{"fieldName": "tradeReportDate", "sortType": "ASC"}],
        }

        if start_date or end_date:
            date_filter: dict = {"fieldName": "tradeReportDate"}
            if start_date:
                date_filter["startDate"] = start_date
            if end_date:
                date_filter["endDate"] = end_date
            body["dateRangeFilters"] = [date_filter]

        rows = self._post(DAILY_SHORT_VOLUME_PATH, body)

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
        return out

    def probe_fields(self, path: str, limit: int = 1) -> list[dict]:
        """Fetch a small sample to inspect available field names for a dataset."""
        return self._post(path, {"limit": limit})
