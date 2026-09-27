# Recipes

Ready-to-send `compute_indicators` bodies. Each block shows everything except `inputs` (and `timestamps`), which you add from your prepared data. The **Needs** line lists which Series to send. Every recipe here has been run against the server as written.

Post-processing formulas (crossovers, %B and so on) are in `signals-and-pitfalls.md`.

## Contents
1. [Trend regime filter](#1-trend-regime-filter)
2. [Golden / death cross](#2-golden--death-cross)
3. [MACD momentum with trend filter](#3-macd-momentum-with-trend-filter)
4. [Volatility stops and position sizing](#4-volatility-stops-and-position-sizing)
5. [Bollinger / Keltner squeeze](#5-bollinger--keltner-squeeze)
6. [Mean reversion (RSI + Bollinger)](#6-mean-reversion-rsi--bollinger)
7. [Donchian breakout (turtle-style)](#7-donchian-breakout-turtle-style)
8. [Volume confirmation](#8-volume-confirmation)
9. [Session and anchored VWAP](#9-session-and-anchored-vwap)
10. [Relative strength, correlation and beta vs a benchmark](#10-relative-strength-correlation-and-beta-vs-a-benchmark)
11. [Candlestick scan with context](#11-candlestick-scan-with-context)
12. [Screen feature set (one symbol per call)](#12-screen-feature-set-one-symbol-per-call)
13. [Parameter sweep](#13-parameter-sweep)
14. [TradingView-parity Stoch RSI](#14-tradingview-parity-stoch-rsi)
15. [Adaptive thresholds with PERCENTRANK](#15-adaptive-thresholds-with-percentrank)

---

## 1. Trend regime filter
**Needs:** high, low, close · **History:** ≥ 450 Bars daily (SMA200 + slope window + ADX warm-up)

```json
{
  "steps": [
    {"id": "sma200", "name": "SMA", "params": {"timeperiod": 200}},
    {"id": "sma200_slope", "name": "LINEARREG_SLOPE", "params": {"timeperiod": 20}, "input_mapping": {"close": "sma200.real"}},
    {"id": "adx14", "name": "ADX", "params": {"timeperiod": 14}},
    {"id": "pdi14", "name": "PLUS_DI", "params": {"timeperiod": 14}},
    {"id": "mdi14", "name": "MINUS_DI", "params": {"timeperiod": 14}}
  ],
  "tail": 5, "precision": 4
}
```
Regime: **uptrend** if close > sma200, slope > 0, ADX > 20 and +DI > −DI. **Downtrend** is the mirror image. Otherwise **range**, where mean-reversion rules suit better than breakout rules.

## 2. Golden / death cross
**Needs:** close · **History:** ≥ 210 + the Bars you scan

```json
{
  "steps": [
    {"id": "sma50_minus_200", "name": "APO", "params": {"fastperiod": 50, "slowperiod": 200, "matype": "SMA"}}
  ],
  "tail": 60, "precision": 4
}
```
The APO value is SMA50 − SMA200 exactly. Its sign is the state (+ golden, − death), and a sign change between consecutive Bars is the cross. Use `"matype": "EMA"` for the EMA variant. Add `{"id":"sma50","name":"SMA","params":{"timeperiod":50}}` and a 200 counterpart if you need the levels too.

## 3. MACD momentum with trend filter
**Needs:** close · **History:** ≥ 350 Bars (unstable EMAs; SMA200)

```json
{
  "steps": [
    {"id": "macd", "name": "MACD", "params": {"fastperiod": 12, "slowperiod": 26, "signalperiod": 9}},
    {"id": "ema200", "name": "EMA", "params": {"timeperiod": 200}}
  ],
  "tail": 10, "precision": 4
}
```
Long setup: `macdhist` crosses above 0 while close > ema200. Hist shrinking toward 0 means momentum is fading. A bearish divergence is a price higher-high with a `macd` lower-high.

## 4. Volatility stops and position sizing
**Needs:** high, low, close · **History:** ≥ 200 Bars

```json
{
  "steps": [
    {"id": "atr14", "name": "ATR", "params": {"timeperiod": 14}},
    {"id": "natr14", "name": "NATR", "params": {"timeperiod": 14}},
    {"id": "st", "name": "SUPERTREND", "params": {"timeperiod": 10, "multiplier": 3.0}},
    {"id": "sar", "name": "SAR", "params": {"acceleration": 0.02, "maximum": 0.2}}
  ],
  "tail": 5, "precision": 4
}
```
- A chandelier-style long stop is highest high(22) − 3×ATR. Get the highest high from DONCHIAN(22) `upperband`.
- Risk-based size = (account × risk%) / (k × ATR).
- SUPERTREND `trend` +1 is long with `supertrend` as the trailing stop. Remember the sign is opposite TradingView's.
- SAR below close means long, and its value is the stop.

## 5. Bollinger / Keltner squeeze
**Needs:** high, low, close · **History:** ≥ 300 Bars (for the 120-Bar percentile)

```json
{
  "steps": [
    {"id": "bb", "name": "BBANDS", "params": {"timeperiod": 20, "nbdevup": 2.0, "nbdevdn": 2.0, "matype": "SMA"}},
    {"id": "kc", "name": "KC", "params": {"timeperiod": 20, "atrperiod": 20, "nbdev": 1.5}},
    {"id": "sd20", "name": "STDDEV", "params": {"timeperiod": 20, "nbdev": 1.0}, "include": false},
    {"id": "sd_rank", "name": "PERCENTRANK", "params": {"timeperiod": 120}, "input_mapping": {"close": "sd20.real"}},
    {"id": "mom", "name": "LINEARREG_SLOPE", "params": {"timeperiod": 20}}
  ],
  "tail": 10, "precision": 4
}
```
Squeeze **on** when the BB upper < KC upper and the BB lower > KC lower. **Fire** is the first Bar the squeeze turns off, with direction from the sign of `mom`. `sd_rank` below 10 confirms volatility is historically compressed for this symbol.

## 6. Mean reversion (RSI + Bollinger)
**Needs:** close (+ high, low for the ADX filter) · **History:** ≥ 300 Bars

```json
{
  "steps": [
    {"id": "rsi2", "name": "RSI", "params": {"timeperiod": 2}},
    {"id": "rsi14", "name": "RSI", "params": {"timeperiod": 14}},
    {"id": "bb", "name": "BBANDS", "params": {"timeperiod": 20, "nbdevup": 2.0, "nbdevdn": 2.0, "matype": "SMA"}},
    {"id": "sma200", "name": "SMA", "params": {"timeperiod": 200}},
    {"id": "adx14", "name": "ADX", "params": {"timeperiod": 14}}
  ],
  "tail": 5, "precision": 4
}
```
Compute %B client-side. Classic entries: RSI2 < 10 above sma200 (Connors-style pullback), or %B < 0 with RSI14 < 30 when ADX < 20. Mean reversion fails in strong trends, which is why ADX is there.

## 7. Donchian breakout (turtle-style)
**Needs:** high, low, close · **History:** ≥ 100 Bars

```json
{
  "steps": [
    {"id": "dc20", "name": "DONCHIAN", "params": {"timeperiod": 20}},
    {"id": "dc55", "name": "DONCHIAN", "params": {"timeperiod": 55}},
    {"id": "dc10", "name": "DONCHIAN", "params": {"timeperiod": 10}},
    {"id": "atr20", "name": "ATR", "params": {"timeperiod": 20}}
  ],
  "tail": 3, "precision": 4
}
```
DONCHIAN includes the current Bar, so test **close[t] > upper[t−1]** (the previous Bar's value). With `tail: 3` you get both. Exit a long on close < dc10 `lowerband[t−1]`. Size units by ATR (N).

## 8. Volume confirmation
**Needs:** high, low, close, volume · **History:** ≥ 150 Bars

```json
{
  "steps": [
    {"id": "obv", "name": "OBV", "include": false},
    {"id": "obv_slope", "name": "LINEARREG_SLOPE", "params": {"timeperiod": 20}, "input_mapping": {"close": "obv.real"}},
    {"id": "price_slope", "name": "LINEARREG_SLOPE", "params": {"timeperiod": 20}},
    {"id": "cmf20", "name": "CMF", "params": {"timeperiod": 20}},
    {"id": "mfi14", "name": "MFI", "params": {"timeperiod": 14}},
    {"id": "rvol20", "name": "RVOL", "params": {"timeperiod": 20}}
  ],
  "tail": 5, "precision": 4
}
```
Confirmed up-move: price_slope > 0 with obv_slope > 0 and CMF > 0. Price up with OBV slope ≤ 0 is a divergence (weak participation). An RVOL above 2 on a breakout Bar strengthens it.

## 9. Session and anchored VWAP
**Needs:** high, low, close, volume, plus a `vol_anchor` Series equal to `volume` with **null before the anchor Bar** (the session open, an earnings date, a swing low).

```json
{
  "steps": [
    {"id": "vwap_anchored", "name": "VWAP", "input_mapping": {"volume": "vol_anchor"}},
    {"id": "atr14", "name": "ATR", "params": {"timeperiod": 14}}
  ],
  "tail": 20, "precision": 4
}
```
The result is null before the anchor and the true anchored VWAP after it. `lookback` reports the anchor index. For several anchors, send one volume Series per anchor and add one Step for each. Price above the anchored VWAP means buyers since the anchor are, on average, in profit.

## 10. Relative strength, correlation and beta vs a benchmark
**Needs:** `close` (asset) and `bench` (benchmark close), aligned on identical dates (inner-join the two histories first) · **History:** ≥ 130 Bars

```json
{
  "steps": [
    {"id": "ret_asset", "name": "ROCP", "params": {"timeperiod": 1}, "include": false},
    {"id": "ret_bench", "name": "ROCP", "params": {"timeperiod": 1}, "input_mapping": {"close": "bench"}, "include": false},
    {"id": "corr60", "name": "CORREL", "params": {"timeperiod": 60}, "input_mapping": {"series_a": "ret_bench.real", "series_b": "ret_asset.real"}},
    {"id": "beta60", "name": "BETA", "params": {"timeperiod": 60}, "input_mapping": {"series_a": "bench", "series_b": "close"}},
    {"id": "roc63_asset", "name": "ROC", "params": {"timeperiod": 63}},
    {"id": "roc63_bench", "name": "ROC", "params": {"timeperiod": 63}, "input_mapping": {"close": "bench"}}
  ],
  "tail": 1, "precision": 4
}
```
- CORREL on **returns**, not prices.
- BETA takes **prices** with **`series_a` = benchmark, `series_b` = asset**. Reversed, it returns a different, wrong number.
- Relative strength = roc63_asset − roc63_bench. For an RS line, divide close by bench client-side and send the result as its own Series if you want Indicators on it.

## 11. Candlestick scan with context
**Needs:** open, high, low, close · **History:** ≥ 60 Bars

```json
{
  "steps": [
    {"id": "engulf", "name": "CDLENGULFING"},
    {"id": "hammer", "name": "CDLHAMMER"},
    {"id": "shooting", "name": "CDLSHOOTINGSTAR"},
    {"id": "mstar", "name": "CDLMORNINGSTAR", "params": {"penetration": 0.3}},
    {"id": "estar", "name": "CDLEVENINGSTAR", "params": {"penetration": 0.3}},
    {"id": "harami", "name": "CDLHARAMI"},
    {"id": "hikkake", "name": "CDLHIKKAKE"},
    {"id": "rsi14", "name": "RSI", "params": {"timeperiod": 14}},
    {"id": "sma20", "name": "SMA", "params": {"timeperiod": 20}}
  ],
  "tail": 10
}
```
Report only non-zero hits, with their timestamp. Keep a bullish hit when RSI < 40 or close < sma20 (it follows weakness), and a bearish hit in the mirror case. For Heikin-Ashi scans, add `{"id":"ha","name":"HA","include":false}` first and map each CDL Step's `open/high/low/close` to `ha.haopen/ha.hahigh/ha.halow/ha.haclose`.

## 12. Screen feature set (one symbol per call)
**Needs:** high, low, close, volume · **History:** 300 Bars daily · **Call:** once per symbol with identical Steps, then rank client-side.

```json
{
  "steps": [
    {"id": "roc21", "name": "ROC", "params": {"timeperiod": 21}},
    {"id": "roc63", "name": "ROC", "params": {"timeperiod": 63}},
    {"id": "roc126", "name": "ROC", "params": {"timeperiod": 126}},
    {"id": "rsi14", "name": "RSI", "params": {"timeperiod": 14}},
    {"id": "adx14", "name": "ADX", "params": {"timeperiod": 14}},
    {"id": "natr14", "name": "NATR", "params": {"timeperiod": 14}},
    {"id": "sma50", "name": "SMA", "params": {"timeperiod": 50}},
    {"id": "sma200", "name": "SMA", "params": {"timeperiod": 200}},
    {"id": "rvol20", "name": "RVOL", "params": {"timeperiod": 20}},
    {"id": "pctrank252", "name": "PERCENTRANK", "params": {"timeperiod": 252}}
  ],
  "tail": 1, "precision": 3
}
```
Compute the % distance from each SMA client-side, (close / sma − 1) × 100, a scale-free feature. (PPO/APO reject `fastperiod: 1`, so they can't do it server-side.) `pctrank252` shows where today's close sits within its 1-year range (0–100). Use `tail: 1` for a snapshot screen. For ML feature matrices, drop `tail` and discard rows inside the largest `lookback` plus the Unstable Period.

## 13. Parameter sweep
**Needs:** close · Up to 50 Steps per call.

```json
{
  "steps": [
    {"id": "rsi7", "name": "RSI", "params": {"timeperiod": 7}},
    {"id": "rsi14", "name": "RSI", "params": {"timeperiod": 14}},
    {"id": "rsi21", "name": "RSI", "params": {"timeperiod": 21}},
    {"id": "bb20_15", "name": "BBANDS", "params": {"timeperiod": 20, "nbdevup": 1.5, "nbdevdn": 1.5, "matype": "SMA"}},
    {"id": "bb20_20", "name": "BBANDS", "params": {"timeperiod": 20, "nbdevup": 2.0, "nbdevdn": 2.0, "matype": "SMA"}},
    {"id": "bb20_25", "name": "BBANDS", "params": {"timeperiod": 20, "nbdevup": 2.5, "nbdevdn": 2.5, "matype": "SMA"}}
  ],
  "precision": 4
}
```
Name ids after their parameters so results are self-documenting. A sweep invites overfitting: choose parameters on in-sample data and report out-of-sample performance.

## 14. TradingView-parity Stoch RSI
**Needs:** close · **History:** ≥ 250 Bars

```json
{
  "steps": [
    {"id": "rsi", "name": "RSI", "params": {"timeperiod": 14}, "include": false},
    {"id": "stochrsi_tv", "name": "STOCH", "params": {"fastk_period": 14, "slowk_period": 3, "slowk_matype": "SMA", "slowd_period": 3, "slowd_matype": "SMA"}, "input_mapping": {"high": "rsi.real", "low": "rsi.real", "close": "rsi.real"}}
  ],
  "tail": 5, "precision": 2
}
```
`slowk` / `slowd` match TradingView's Stoch RSI K / D (14, 14, 3, 3).

## 15. Adaptive thresholds with PERCENTRANK
**Needs:** high, low, close · **History:** ≥ 400 Bars

```json
{
  "steps": [
    {"id": "natr14", "name": "NATR", "params": {"timeperiod": 14}},
    {"id": "natr_rank", "name": "PERCENTRANK", "params": {"timeperiod": 252}, "input_mapping": {"close": "natr14.real"}},
    {"id": "rsi14", "name": "RSI", "params": {"timeperiod": 14}},
    {"id": "rsi_p90", "name": "PERCENTILE", "params": {"timeperiod": 252, "percentile": 90.0}, "input_mapping": {"close": "rsi14.real"}},
    {"id": "rsi_p10", "name": "PERCENTILE", "params": {"timeperiod": 252, "percentile": 10.0}, "input_mapping": {"close": "rsi14.real"}}
  ],
  "tail": 5, "precision": 3
}
```
Use the symbol's own RSI 10th and 90th percentiles instead of a fixed 30/70. Assets differ, so a fixed threshold means different things on a utility stock and on a crypto pair. `natr_rank` > 80 flags a high-volatility regime (widen stops, cut size).
