---
name: technical-analysis
description: Build correct, reproducible technical-analysis calculations with the ta-mcp server (TA-Lib 0.8 via the list_indicators, describe_indicator and compute_indicators tools). Covers turning OHLCV data into call payloads, choosing Indicators and parameters that match platform conventions such as TradingView, sizing history for warm-up, batching and chaining Steps, and turning Outputs into signals, screens and backtest features without look-ahead bias. Use this whenever a task involves technical indicators (RSI, MACD, Bollinger Bands, ATR, ADX, moving averages, SuperTrend, VWAP, Keltner, stochastics, OBV and the like), candlestick patterns, trading-signal rules, stock or crypto screens, feature engineering from price data, or any call to the ta-mcp tools, even when TA-Lib is not named.
---

# Technical analysis with ta-mcp

ta-mcp is a **stateless calculator**. You send price Series, it runs TA-Lib and returns Outputs aligned Bar-for-Bar with your input. It fetches no market data and remembers nothing between calls. Getting correct numbers depends on how you prepare the data and build the call, and getting useful conclusions depends on how you read the Outputs. This skill covers both.

Three tools:

| Tool | Use it to |
|---|---|
| `list_indicators(group?)` | Browse names. Rarely needed: the tables in `references/indicators.md` cover the catalogue. |
| `describe_indicator(names)` | Confirm the Default Series, parameter names/defaults, Output names and caveats. **One call, all names.** |
| `compute_indicators(inputs, steps, timestamps?, tail?, precision?)` | Run every Indicator you need over one dataset in a single call. |

## Workflow

1. **Get and normalise the data** (see [Preparing inputs](#preparing-inputs)). The data comes from the user's files, another MCP server, or code you run. If none is available, ask for it. Never invent prices.
2. **Pick Indicators and explicit parameters** for the job. Open `references/indicators.md` for conventional settings and cross-platform parity notes, and `references/recipes.md` for ready-made Step lists.
3. **Describe what you're unsure of.** Make one `describe_indicator` call covering every name whose Outputs or parameters you haven't confirmed, especially the TA-Lib 0.8 additions (SUPERTREND, KC, SMI, KDJ, FRACTAL, VWAP…). Skip it for staples you already know.
4. **Make one `compute_indicators` call per dataset** with all Steps batched. Use `tail` and `precision` so the response holds only what you'll read.
5. **Post-process and report.** Derive signals client-side (see `references/signals-and-pitfalls.md`). State the parameters, the Bar interval, the data range and any assumptions (gap policy, adjusted prices) so the result can be reproduced.

## Preparing inputs

`inputs` is a dict of **equal-length arrays, oldest Bar first**. The Default Series names are `open`, `high`, `low`, `close` and `volume`, plus `periods` for MAVP and `series_a`/`series_b` for CORREL and BETA. For BETA, `series_a` is the **benchmark** and `series_b` the **asset**, both as prices. Swapped, it silently returns a different number. Any other name is allowed and reached through `input_mapping`. Series no Step reads are ignored, so don't send `volume` or `open` unless something reads them. Each unused Series still costs tokens.

For CSV or JSON files, run the bundled script (`scripts/` in this skill's directory, stdlib Python only) instead of hand-transcribing numbers:

```bash
python <skill-dir>/scripts/prepare_inputs.py data.csv --bars 400 --fields high,low,close --decimals 4
```

It detects columns, sorts oldest-first, drops duplicate timestamps, applies a gap policy (`--gaps drop|ffill|error`), can switch to split/dividend-adjusted prices (`--adjusted`), keeps the last N Bars, and prints `{"inputs": ..., "timestamps": ...}` ready to paste into the call. Pass `--help` for all options.

Rules the server enforces, and why:

- **No Gaps.** A null or NaN after the first real value is rejected, because TA-Lib silently corrupts everything after it (RSI becomes 0.0 for good). Before calling, decide whether to drop the Bar or forward-fill it (repeat the previous close as O/H/L/C, with volume 0), and say which you did.
- **Leading nulls are fine.** The server starts after the longest leading-null run. That makes them a tool as well: they **anchor** a cumulative Indicator. For a session VWAP, or OBV/AD from a chosen date, send a copy of `volume` that is null before the anchor Bar and map to it: `{"id":"vwap_today","name":"VWAP","input_mapping":{"volume":"vol_today"}}`.
- **Caps:** by default at most 10,000 Bars and 50 Steps per call (operators may lower them). Most Indicators need far less history than people send.
- **Timestamps** are optional opaque labels (ISO strings or epoch numbers). Send them when you'll report dates. With `tail`, they're trimmed together with the Outputs.

## Always pass explicit parameters

TA-Lib's defaults often aren't what practitioners mean: **SMA/EMA/WMA/DEMA/TEMA default to 30**, STOCH to fastk 5, STOCHRSI to 5/3, STDDEV and BETA to 5, T3 to 5, and MACDEXT to *SMA* legs. A Step that omits `params` is ambiguous to anyone reading or reproducing it. Write every parameter out, e.g. `{"timeperiod": 14}`. MA Types go by name: `SMA`, `EMA`, `WMA`, `DEMA`, `TEMA`, `TRIMA`, `KAMA`, `MAMA`, `T3`, `HMA`, `ZLEMA`, `RMA` (RMA is Wilder smoothing).

When the user names a platform ("match TradingView", "like pandas-ta"), check the parity notes in `references/indicators.md`. Several Indicators differ by construction, not just by parameters. For example, SUPERTREND's `trend` sign is inverted relative to TradingView's, and TA-Lib's VWAP never resets at session boundaries.

## How much history to send

`Bars needed = lookback + Bars you'll actually read`. The first `lookback` Bars come back null. `describe_indicator` reports lookback for default parameters, and each result reports the actual value.

Recursive Indicators have an **Unstable Period**: EMA, RMA, RSI, ATR, NATR, ADX/DX/±DI/±DM, CMO, KAMA, MAMA, T3, RVI, HA and HT_*. Their early values depend on where your history starts, so two systems given different histories disagree. Measured on RSI(14):

| Bars supplied | Last-value difference from a 600-Bar run |
|---|---|
| 50 (~3.5×) | ~0.15 RSI points |
| 100 (~7×) | ~0.006 |
| 150 (~10×) | ~0.0001 |

Rules of thumb: for unstable Indicators, send **≥ 10× the longest period + the Bars you'll read** when values must match another platform or are compared across runs. 5× is fine for a qualitative read. Hilbert-transform (HT_*) and MAMA want 100+ Bars beyond their lookback. Chained Steps add their lookbacks together.

## Building Steps

```json
{
  "inputs": {"high": [...], "low": [...], "close": [...]},
  "timestamps": ["2026-01-02", "..."],
  "steps": [
    {"id": "ema20",  "name": "EMA",  "params": {"timeperiod": 20}},
    {"id": "ema50",  "name": "EMA",  "params": {"timeperiod": 50}},
    {"id": "rsi14",  "name": "RSI",  "params": {"timeperiod": 14}},
    {"id": "atr14",  "name": "ATR",  "params": {"timeperiod": 14}},
    {"id": "adx14",  "name": "ADX",  "params": {"timeperiod": 14}}
  ],
  "tail": 5,
  "precision": 4
}
```

- **ids** key the results. Make them self-describing (`rsi14`, `bb20_2`) and never put a `.` in them.
- **Parameter sweeps** are just more Steps: `rsi7`, `rsi14` and `rsi21` over the same inputs in one call.
- **Chaining.** A later Step reads an earlier Step's Output as `<id>.<output>` through `input_mapping`. Set `include: false` on intermediates you don't need returned. Chained reads always use full precision and full history, whatever `tail` and `precision` say. Common chains:
  - RSI of OBV: `{"id":"obv","name":"OBV","include":false}`, then `{"id":"rsi_obv","name":"RSI","params":{"timeperiod":14},"input_mapping":{"close":"obv.real"}}`
  - A signal line on any oscillator: `{"name":"EMA","input_mapping":{"close":"<id>.real"}}`
  - Candlestick patterns on Heikin-Ashi candles: map `open/high/low/close` to `ha.haopen/ha.hahigh/ha.halow/ha.haclose`
  - Bands around an oscillator: BBANDS with `{"close":"rsi14.real"}`
- **No arithmetic Indicators.** Math Operators (ADD, SUB, MAX…) are excluded from the catalogue. Use Indicators that already compute a difference: `APO` (fast MA − slow MA, with any `matype`, so the sign of APO(50,200,SMA) *is* the golden/death-cross state), `PPO` (as a percentage), MACD's `macdhist`, `AROONOSC`, `LINEARREG_SLOPE`. Do anything else client-side.
- **Multiple symbols or timeframes** each need their own call, because every Step reads the same Series. Resample to higher timeframes client-side before sending, and never mix intervals in one `inputs`. More than 50 Steps? Split them into several calls over the same inputs.

## Reading results

```json
{"results": {"rsi14": {"name": "RSI", "outputs": {"real": [..]}, "lookback": 14}}, "timestamps": [..]}
```

- Outputs have the same length as the input (or `tail`), aligned index-for-index with `timestamps`. The last element is the most recent Bar.
- `null` means "no value yet" (inside the lookback) or undefined for that Bar (e.g. VWMA on zero volume). Never treat it as zero.
- Output names differ by Indicator: `real`, `integer`, `upperband/middleband/lowerband`, `macd/macdsignal/macdhist`, `slowk/slowd`, `supertrend/trend` and so on. Read the names from the result or from `describe_indicator` rather than guessing.
- Candlestick Signals: `+100` bullish, `-100` bearish, `0` none, and `±200` for a confirmed pattern (e.g. CDLHIKKAKE). FRACTAL uses `100`/`0` flags on the Bar that *confirms* the swing, not on the swing Bar itself.
- To judge a crossover or a slope you need at least 2 Bars. Set `tail` to what the rule looks back over, not to 1.

## Errors

Every error names the fix: close matches for a misspelled name, the valid parameters with their types and defaults, the valid MA Types, the Series an Indicator reads, the index of a Gap, or which Step failed. Read it, correct that one thing and resend. Don't fall back to defaults or drop the Step.

## Reporting to a pipeline or user

Include: symbol, interval, first and last timestamp, Bar count, adjusted or raw prices, gap policy, and each Indicator with its full parameters. Mark any value still inside its Unstable Period as provisional. Present computed values as computed facts and interpretations as heuristics. Technical Indicators describe past prices; they don't predict returns, and a signal rule isn't validated until it has been backtested out-of-sample.

## Reference files

- `references/indicators.md` covers **what to compute**: the catalogue by purpose, with conventional parameters, Output meanings and ranges, and parity notes against TradingView and pandas-ta. Open it when choosing Indicators or matching another platform.
- `references/recipes.md` has **ready-to-send Step lists**: trend filters, crossovers, volatility stops, squeezes, mean reversion, volume confirmation, relative strength and beta, candlestick scans, screen feature sets, parameter sweeps.
- `references/signals-and-pitfalls.md` covers **turning Outputs into rules** (crossovers, thresholds, divergence, regime filters), plus look-ahead bias, repainting, data hygiene and the reproducibility checklist. Open it whenever you write signal or backtest logic.
- `scripts/prepare_inputs.py` converts a CSV or JSON OHLCV file into the `inputs`/`timestamps` payload.
