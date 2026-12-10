# Trading Signal Benchmark

The following are observed results from this project's saved BTCUSDT, 1-hour, 400-candle experiments. The standalone runs share the same reported candle range; the GPT + Jev run starts and ends two candles later. Brier is lower-is-better; its scored-window count is shown in parentheses. Inference latency is average time per call.

Win rate, strategy return, and outperformance versus buy-and-hold are trading-performance metrics. Latency and token use are operational metrics. In this GPT-versus-hybrid sample, the hybrid had higher observed win rate and return alongside lower inference time and token use: these results show gains in both areas, not an efficiency-for-performance trade-off. However, the hybrid's GPT Brier score was worse, so not every metric improved. These limited-sample, simplified backtests are indicative, not realistic performance estimates or proof of future outperformance. Brier measures probability calibration, while agreement measures repeatability.

Recorded candle range (UTC) for all three standalone runs: **Oct 22, 2026, 06:00 – Nov 7, 2026, 21:00**.

| Configuration | Win rate | Strategy return | Outperformance vs. buy-and-hold | Trade-success Brier | Mean inference latency | Output tokens | Agreement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-235B-A22B-2507 (`qwen/qwen3-235b-a22b-2507`) alone, 2 calls/window | 39.3% | +0.30% | +8.55 pp | 0.257 (31) | 13.35 s/call | 11,181 | **97.0%** |
| GPT-6 Luna alone, 2 calls/window | 55.0% | +1.01% | +9.34 pp | **0.214 (32)** | 12.35 s/call | 40,129 | 62.9% |
| Jev 1.14 alone, 2 calls/window | 63.0% | +0.14% | +8.33 pp | 0.263 (28) | **2.21 s/call** | **6,976** | 96.9% |

![Standalone model benchmark](dash_images/chart1_multimodel_benchmark_table1.png)

Bold marks only the best value in each metric column (lower is better for Brier, latency, and output tokens). Agreement is repeat-call direction consistency for each standalone model.

## GPT-6 Luna + Jev 1.14 hybrid compared with GPT-6 Luna alone

The optimized call-mix variant replaces the second GPT-6 Luna call in each window with one Jev 1.14 call. It is designed to combine GPT with a faster decision model, but is not a controlled proof of improved overall efficiency. Both saved runs contain 35 test windows and 70 inference requests: GPT-6 Luna alone makes two GPT requests per window; the hybrid makes one GPT and one Jev request per window. The hybrid run covers a slightly shifted candle range (two candles later at both ends).

Recorded candle ranges (UTC): **GPT-6 Luna alone:** Oct 22, 2026, 06:00 – Nov 7, 2026, 21:00; **GPT-6 Luna + Jev 1.14 hybrid:** Oct 22, 2026, 08:00 – Nov 7, 2026, 23:00.

| Metric | GPT-6 Luna alone, 2 GPT calls/window | GPT-6 Luna + Jev 1.14, 1 call/model/window | Observed difference |
| --- | ---: | ---: | ---: |
| Win rate | 55.0% | 77.3% | +22.3 percentage points |
| Strategy return | +1.01% | +2.69% | +1.68 percentage points |
| Outperformance vs. buy-and-hold | +9.34 pp | +10.14 pp | +0.80 percentage points |
| GPT trade-success Brier | 0.214 (32) | 0.266 (34) | +0.052; worse calibration in the hybrid run |
| Mean inference time per window | 24.70 s (2 GPT calls) | 13.13 s (1 GPT + 1 Jev call) | 11.57 s lower (-46.8%) |
| Output tokens, all models (full run) | 40,129 | 24,861 | 15,268 fewer (-38.0%); hybrid total includes Jev output |
| Average output tokens per inference request | 573 per GPT request | 355 averaged across GPT and Jev requests | 218 fewer (-38.0%); hybrid average mixes two models |

![GPT and Jev hybrid efficiency comparison](dash_images/chart2_hybrid_efficiency_table2.png)

The observed differences do not prove Jev caused the hybrid results or that they will generalize. In these saved tests, Jev's clearest standalone strengths are speed and high repeat-call direction agreement. Hybrid returns belong to the combined agreement strategy; individual model Brier scores do not represent individual strategy returns. Ambiguous outcomes were excluded from Brier.

For a stronger comparison, keep the same symbol, interval, candles, horizon, preprocessor, risk rules, and prompt-to-model order. Review each model's Brier score together with its scored/excluded window counts, and review hybrid returns separately from standalone returns.

For an interactive view of the benchmark, see the [Trading Signal Benchmark](https://www.eventum.ai/jev-builds/trading-signal-benchmark).

See the [README](README.md) for project setup and usage.
