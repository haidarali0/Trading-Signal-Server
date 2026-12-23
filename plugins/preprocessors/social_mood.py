"""Daily mention counts and sentiment index for the analysed coin, from AssetFeed."""

from __future__ import annotations

import os
import time
from datetime import date
from statistics import mean, median
from typing import Any

import requests

from plugins.preprocessing import PreprocessingPlugin

API_URL = "https://api.assetfeed.com/api/v2/"
QUOTE_ASSETS = ("FDUSD", "USDT", "USDC", "TUSD", "BUSD", "BTC", "ETH", "BNB", "EUR", "TRY")
DEFAULT_DAYS = 7
# Windows the API accepts; a key may read less than the longest one.
ALLOWED_DAYS = (3, 7, 14, 30, 90, 180, 365)
MIN_EARLIER_DAYS = 3
# Replies are shared by every candle of a run; a failure is retried sooner.
CACHE_SECONDS = 6 * 60 * 60
ERROR_CACHE_SECONDS = 15 * 60

_CACHE: dict[tuple, tuple[float, Any, str | None]] = {}


class _Unavailable(Exception):
    """The data could not be read; the message says why."""


class SocialMoodPreprocessor(PreprocessingPlugin):
    """Add the coin's latest daily mention count and sentiment index (needs ASSETFEED_API_KEY)."""

    def transform(self, market_data: dict[str, Any]) -> dict[str, Any]:
        api_key = os.getenv("ASSETFEED_API_KEY", "").strip()
        if not api_key:
            return _unavailable("Set ASSETFEED_API_KEY to use social_mood.")

        days_setting = os.getenv("ASSETFEED_DAYS", "").strip() or str(DEFAULT_DAYS)
        if days_setting not in {str(n) for n in ALLOWED_DAYS}:
            return _unavailable("ASSETFEED_DAYS must be one of 3, 7, 14, 30, 90, 180 or 365.")

        symbol = str((market_data.get("market") or {}).get("symbol") or "").upper()
        base = _base_asset(symbol)
        candle_date = _candle_date(market_data)
        if not base or not candle_date:
            return _unavailable("Needs market.symbol (a pair such as BTCUSDT) and a candle time.")

        try:
            coin = _get("get_crypto_details", {"identifier": base}, api_key)
            if str(coin.get("symbol", "")).upper() != base:
                return _unavailable(f"AssetFeed has no coin matching {base}.")
        except _Unavailable as error:
            return _unavailable(str(error))

        errors = []
        days: dict[str, list] = {}
        for kind in ("mentions", "index"):
            params = {"class": "crypto", "identifier": base, "kind": kind, "days": int(days_setting)}
            try:
                series = _get("get_chart_data", params, api_key).get("series")
            except _Unavailable as error:
                errors.append(str(error))
                series = None
            days[kind] = _days_before(series, candle_date)

        if not days["mentions"] and not days["index"]:
            return _unavailable(errors[0] if errors else "No AssetFeed days dated before this candle.")

        return {
            "status": "ok",
            "source": "AssetFeed daily data about posts on the coin (UTC days before the candle's date)",
            "coin": {"symbol": base, "name": coin.get("name")},
            "mentions": _mentions(days["mentions"], candle_date),
            "mood": _mood(days["index"], candle_date),
        }


def _unavailable(reason: str) -> dict[str, Any]:
    return {"status": "unavailable", "reason": reason}


def _base_asset(symbol: str) -> str | None:
    for quote in QUOTE_ASSETS:
        if symbol.endswith(quote) and len(symbol) > len(quote):
            return symbol[: -len(quote)]
    return None


def _candle_date(market_data: dict[str, Any]) -> date | None:
    """Date of the newest candle; price_history is ordered newest first."""
    history = market_data.get("price_history") or []
    try:
        return date.fromisoformat(str(history[0]["time"])[:10])
    except (IndexError, KeyError, TypeError, ValueError):
        return None


def _get(endpoint: str, params: dict[str, Any], api_key: str) -> dict[str, Any]:
    cache_key = (endpoint, *sorted(params.items()))
    cached = _CACHE.get(cache_key)
    if cached is None or cached[0] <= time.monotonic():
        data, error = None, None
        try:
            response = requests.get(
                API_URL + endpoint,
                params=params,
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json()["data"]
                if not isinstance(data, dict):
                    error = "AssetFeed returned an unexpected reply."
            else:
                error = _refusal(response)
        except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
            error = f"AssetFeed request failed ({type(exc).__name__})."
        ttl = ERROR_CACHE_SECONDS if error else CACHE_SECONDS
        cached = _CACHE[cache_key] = (time.monotonic() + ttl, data, error)
    if cached[2]:
        raise _Unavailable(cached[2])
    return cached[1]


def _refusal(response: Any) -> str:
    """Say why a request was refused, using the API's own message when it sends one."""
    text = f"AssetFeed request failed (HTTP {response.status_code})."
    try:
        message = response.json()["error"]["message"]
    except (KeyError, TypeError, ValueError):
        return text
    return f"{text} {message}"


def _days_before(series: Any, candle_date: date) -> list[tuple[date, float]]:
    """Days dated before the candle that have a value, oldest first. Null is not zero."""
    found = []
    for point in series or []:
        try:
            day = date.fromisoformat(point["date"])
            value = point["value"]
        except (KeyError, TypeError, ValueError):
            continue
        if day < candle_date and isinstance(value, (int, float)):
            found.append((day, value))
    return sorted(found)


def _mentions(days: list[tuple[date, float]], candle_date: date) -> dict[str, Any] | None:
    if not days:
        return None
    day, count = days[-1]
    earlier = [value for _, value in days[:-1]]
    usual = median(earlier) if len(earlier) >= MIN_EARLIER_DAYS else None
    return {
        "date": day.isoformat(),
        "age_days": (candle_date - day).days,
        "count": count,
        "usual": usual,
        "ratio_to_usual": round(count / usual, 2) if usual else None,
        "days_compared": len(earlier),
    }


def _mood(days: list[tuple[date, float]], candle_date: date) -> dict[str, Any] | None:
    if not days:
        return None
    day, index = days[-1]
    earlier = [value for _, value in days[:-1]]
    average = round(mean(earlier), 1) if len(earlier) >= MIN_EARLIER_DAYS else None
    return {
        "date": day.isoformat(),
        "age_days": (candle_date - day).days,
        "scale": "0 very bearish, 100 very bullish",
        "index": index,
        "earlier_average": average,
        "change": round(index - average, 1) if average is not None else None,
        "days_compared": len(earlier),
    }
