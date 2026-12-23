# Social-mood preprocessor

**Model compatibility:** Model-agnostic feature output. GenAI/chat models read it
with the rest of the market context. The current Jev typed-choice adapter does
not turn it into choice options.

The `social_mood` preprocessor adds what people are posting about the analysed
coin, using daily data from [AssetFeed](https://assetfeed.com/market-data/api?utm_source=github&utm_medium=pr&utm_campaign=integrations&utm_content=Trading-Signal-Server),
under `derived_features.social_mood`:

- `mentions`: the post count of the latest available day, `usual` (the median of
  the earlier days in the window) and `ratio_to_usual`.
- `mood`: the sentiment index of the latest available day, from 0 (very bearish)
  to 100 (very bullish), the average of the earlier days and the change from it.

It is context, not a forecast or a trading signal.

## Use

Set `ASSETFEED_API_KEY` in your environment or `.env`, then:

```bash
python main.py --preprocessors social_mood
python main.py --preprocessors fibonacci social_mood
```

## What to expect

- It asks for 7 days; set `ASSETFEED_DAYS` to 3, 7, 14, 30, 90, 180 or 365 to
  change that. On the free AssetFeed plan, history covers 7 days. The data lags: the latest day may be the day before
  yesterday, so check `date` and `age_days`.
- A candle only sees days dated before its own date. Data for a day is published
  after the day ends, so a backtest can see a day slightly earlier than a live
  run would have.
- In backtests, candles older than the requested window get `"status": "unavailable"`.
- Days without a value are skipped, never read as zero. With fewer than 3 earlier
  days there is no comparison (`null`).
- A missing key or a refused request (rejected key, no requests left, window
  longer than the key allows) also gives `"status": "unavailable"` with the reason; the run
  continues.
- This preprocessor makes network calls: one coin lookup and two daily series per
  symbol. Replies are reused for 6 hours within a process.

## Implementation

`plugins.preprocessors.social_mood.SocialMoodPreprocessor` implements
`PreprocessingPlugin.transform(market_data)`.
