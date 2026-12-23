"""SocialMoodPreprocessor tests. All API replies are mocked; no network, no real key."""

from datetime import datetime, timedelta, timezone

import pytest
import requests

from plugins import apply_preprocessors
from plugins.preprocessors import social_mood
from plugins.preprocessors.social_mood import SocialMoodPreprocessor

TODAY = datetime.now(timezone.utc).date()
# Seven days, oldest first, ending the day before yesterday.
DAYS = [(TODAY - timedelta(days=offset)).isoformat() for offset in range(8, 1, -1)]
MENTIONS = [100, 120, 80, 110, 90, 130, 210]
INDEX = [40, 44, 50, 46, 48, 42, 60]


# Error texts as the API words them.
MESSAGES = {
    401: "Invalid or revoked API key.",
    403: "This key cannot read that many days.",
    429: "This key has no requests left.",
}


class Reply:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self.data = data

    def json(self):
        if self.status_code == 200:
            return {"success": True, "data": self.data}
        return {"success": False, "error": {"code": "x", "message": MESSAGES.get(self.status_code, "Nope.")}}


class FakeAPI:
    def __init__(self, mentions=MENTIONS, index=INDEX):
        self.series = {"mentions": mentions, "index": index}
        self.coin = {"symbol": "BTC", "name": "Bitcoin"}
        self.status = {}
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        endpoint = url.rsplit("/", 1)[-1]
        self.calls.append((endpoint, dict(params), dict(headers)))
        kind = params.get("kind", endpoint)
        if kind in self.status:
            return Reply(self.status[kind])
        if endpoint == "get_crypto_details":
            return Reply(200, self.coin)
        series = [{"date": d, "value": v} for d, v in zip(DAYS, self.series[kind])]
        return Reply(200, {"series": series})


@pytest.fixture
def api(monkeypatch):
    fake = FakeAPI()
    monkeypatch.setenv("ASSETFEED_API_KEY", "test-key")
    monkeypatch.setattr(social_mood.requests, "get", fake)
    social_mood._CACHE.clear()
    return fake


def payload(candle_day=None, symbol="BTCUSDT"):
    candle_day = candle_day or TODAY.isoformat()
    return {
        "market": {"symbol": symbol},
        "price_history": [{"time": f"{candle_day} 10:00:00", "close": 100.0}],
    }


def test_live_candle_gets_latest_day_compared_with_earlier_days(api):
    result = SocialMoodPreprocessor().transform(payload())

    assert result["status"] == "ok"
    assert result["coin"] == {"symbol": "BTC", "name": "Bitcoin"}
    assert result["mentions"] == {
        "date": DAYS[-1],
        "age_days": 2,
        "count": 210,
        "usual": 105,
        "ratio_to_usual": 2.0,
        "days_compared": 6,
    }
    assert result["mood"]["date"] == DAYS[-1]
    assert result["mood"]["index"] == 60
    assert result["mood"]["earlier_average"] == 45.0
    assert result["mood"]["change"] == 15.0

    endpoints = [(endpoint, params) for endpoint, params, _ in api.calls]
    assert endpoints == [
        ("get_crypto_details", {"identifier": "BTC"}),
        ("get_chart_data", {"class": "crypto", "identifier": "BTC", "kind": "mentions", "days": 7}),
        ("get_chart_data", {"class": "crypto", "identifier": "BTC", "kind": "index", "days": 7}),
    ]
    assert all(headers == {"Authorization": "Bearer test-key"} for _, _, headers in api.calls)


def test_historical_candle_never_sees_its_own_day_or_later(api):
    result = SocialMoodPreprocessor().transform(payload(candle_day=DAYS[4]))

    assert result["mentions"]["date"] == DAYS[3]
    assert result["mentions"]["count"] == 110
    assert result["mentions"]["usual"] == 100
    assert result["mentions"]["days_compared"] == 3
    assert result["mood"]["date"] == DAYS[3]


def test_too_few_earlier_days_gives_a_count_but_no_comparison(api):
    result = SocialMoodPreprocessor().transform(payload(candle_day=DAYS[3]))

    assert result["mentions"]["count"] == 80
    assert result["mentions"]["usual"] is None
    assert result["mentions"]["ratio_to_usual"] is None
    assert result["mood"]["earlier_average"] is None
    assert result["mood"]["change"] is None


def test_null_days_are_skipped_instead_of_counted_as_zero(api):
    api.series["index"] = [40, 44, None, 46, 48, 42, None]

    mood = SocialMoodPreprocessor().transform(payload())["mood"]

    assert mood["date"] == DAYS[5]
    assert mood["index"] == 42
    assert mood["earlier_average"] == 44.5
    assert mood["days_compared"] == 4


def test_all_null_index_leaves_mood_empty(api):
    api.series["index"] = [None] * 7

    result = SocialMoodPreprocessor().transform(payload())

    assert result["mood"] is None
    assert result["mentions"]["count"] == 210


def test_candle_older_than_the_window_is_unavailable(api):
    result = SocialMoodPreprocessor().transform(payload(candle_day=DAYS[0]))

    assert result == {
        "status": "unavailable",
        "reason": "No AssetFeed days dated before this candle.",
    }


def test_missing_key_makes_no_request(api, monkeypatch):
    monkeypatch.delenv("ASSETFEED_API_KEY")

    result = SocialMoodPreprocessor().transform(payload())

    assert result["status"] == "unavailable"
    assert "ASSETFEED_API_KEY" in result["reason"]
    assert api.calls == []


def test_index_error_still_returns_mentions(api):
    api.status["index"] = 422

    result = SocialMoodPreprocessor().transform(payload())

    assert result["status"] == "ok"
    assert result["mood"] is None
    assert result["mentions"]["count"] == 210


def test_api_error_is_reported_once_and_not_retried_for_every_candle(api):
    api.status["get_crypto_details"] = 429

    first = SocialMoodPreprocessor().transform(payload())
    second = SocialMoodPreprocessor().transform(payload(candle_day=DAYS[5]))

    assert first == second == {
        "status": "unavailable",
        "reason": "AssetFeed request failed (HTTP 429). This key has no requests left.",
    }
    assert len(api.calls) == 1


@pytest.mark.parametrize("status", [401, 403, 429])
def test_refused_request_says_why(api, status):
    api.status["mentions"] = status
    api.status["index"] = status

    result = SocialMoodPreprocessor().transform(payload())

    assert result == {
        "status": "unavailable",
        "reason": f"AssetFeed request failed (HTTP {status}). {MESSAGES[status]}",
    }


def test_days_setting_changes_the_window(api, monkeypatch):
    monkeypatch.setenv("ASSETFEED_DAYS", "30")

    SocialMoodPreprocessor().transform(payload())

    assert [params.get("days") for _, params, _ in api.calls] == [None, 30, 30]


def test_unsupported_days_setting_makes_no_request(api, monkeypatch):
    monkeypatch.setenv("ASSETFEED_DAYS", "10")

    result = SocialMoodPreprocessor().transform(payload())

    assert "ASSETFEED_DAYS" in result["reason"]
    assert api.calls == []


def test_network_error_does_not_break_the_run(api, monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(social_mood.requests, "get", fail)

    result = SocialMoodPreprocessor().transform(payload())

    assert result["reason"] == "AssetFeed request failed (ConnectionError)."


def test_unusable_input_and_wrong_coin_match_are_unavailable(api):
    preprocessor = SocialMoodPreprocessor()

    assert preprocessor.transform({})["status"] == "unavailable"
    assert preprocessor.transform(payload(symbol="BTC"))["status"] == "unavailable"
    assert preprocessor.transform({"market": {"symbol": "BTCUSDT"}})["status"] == "unavailable"
    assert api.calls == []

    api.coin = {"symbol": "OTHER", "name": "Other"}
    assert preprocessor.transform(payload())["status"] == "unavailable"


def test_builtin_name_adds_features_and_reuses_replies_across_candles(api):
    market_data = payload()

    processed = apply_preprocessors(market_data, ["social_mood"])
    apply_preprocessors(payload(candle_day=DAYS[5]), ["social_mood"])

    assert processed["derived_features"]["social_mood"]["mentions"]["count"] == 210
    assert "derived_features" not in market_data
    assert len(api.calls) == 3
