# Indicator guide

The catalogue organised by job, with conventional parameters, what to read, and how TA-Lib's version compares with other platforms. **Every behaviour marked ✓ was verified against this server.** Parameters are written as `params` objects to paste in.

## Contents
1. [Choosing a set](#choosing-a-set)
2. [Trend: moving averages](#trend-moving-averages)
3. [Trend strength and direction](#trend-strength-and-direction)
4. [Momentum and oscillators](#momentum-and-oscillators)
5. [Volatility, bands, channels, stops](#volatility-bands-channels-stops)
6. [Volume and money flow](#volume-and-money-flow)
7. [Statistics and relative performance](#statistics-and-relative-performance)
8. [Price transforms](#price-transforms)
9. [Cycle (Hilbert transform)](#cycle-hilbert-transform)
10. [Candlestick patterns](#candlestick-patterns)
11. [Platform parity cheat-sheet](#platform-parity-cheat-sheet)

---

## Choosing a set

Pick **one Indicator per question**. Several oscillators computed from the same closes (RSI, STOCH, WILLR, CCI) are highly correlated. Stacking them adds no confirmation, only false confidence and multiple-testing risk.

| Question | Good first choice | Alternatives |
|---|---|---|
| Which way is the trend? | EMA/SMA stack, slope of SMA200 | SUPERTREND `trend`, LINEARREG_SLOPE, HMA |
| Is it trending or ranging? | ADX(14) | VHF(28), ER(10), HT_TRENDMODE |
| Is the move stretched? | RSI(14) | STOCH, WILLR, CCI(20), BBANDS %B |
| Is momentum turning? | MACD(12,26,9) hist | PPO, TSI, SMI, AO/AC |
| How volatile is it, and where's a stop? | ATR(14), NATR | KC, SUPERTREND, SAR, STDDEV |
| Is volume confirming? | OBV, CMF(20) | AD/ADOSC, MFI, RVOL, VWAP |
| How does it move with a benchmark? | CORREL, BETA | ROC ratio client-side |
| Is there a reversal candle? | CDLENGULFING, CDLHAMMER… | run on HA candles for smoother reads |

## Trend: moving averages

All read `close`. Output: `real`. **Always set `timeperiod`**: the TA-Lib default is 30.

| Name | Typical params | Notes |
|---|---|---|
| SMA | 20 / 50 / 200 | Stable (no Unstable Period). The 50/200 cross is the classic regime marker. |
| EMA | 9 / 12 / 20 / 21 / 26 / 50 | Seeded with the SMA of the first `timeperiod` Bars, then recursive. **Unstable**: send 10× the period for parity. |
| WMA | 10–50 | Linear weights. Stable. |
| DEMA, TEMA | 20–30 | Less lag, more overshoot. Long lookback (TEMA(30) = 87 Bars). |
| TRIMA | 20–30 | Double-smoothed SMA. Very smooth and laggy. |
| KAMA | 10 (TA-Lib uses fixed fast 2 / slow 30) | Adapts to efficiency. Flat in chop. Unstable. |
| T3 | `{"timeperiod":5,"vfactor":0.7}` | Tillson. Unstable. |
| HMA | 9 / 20 / 55 | Hull. Low lag. Matches TradingView's `ta.hma`. |
| ZLEMA | 20–50 | Zero-lag EMA. |
| RMA | 14 | Wilder's smoothing (the SMMA/RMA used inside RSI and ATR). Unstable. |
| MA | `{"timeperiod":N,"matype":"EMA"}` | Generic: any MA Type by name. |
| MAMA | `{"fastlimit":0.5,"slowlimit":0.05}` | Outputs `mama`, `fama`. A MAMA/FAMA cross is the signal. Needs long history. |
| MAVP | reads `close` + `periods` | Variable period per Bar. `periods` is a Series you supply (e.g. derived from volatility). |
| VWMA | reads `close`,`volume` | Volume-weighted MA. Null where the window volume is 0. |
| HT_TRENDLINE | none | Hilbert instantaneous trendline. Lookback 63 plus a long unstable stretch. |
| MIDPOINT / MIDPRICE | 14 | (max+min)/2 of close, or of high/low. |

**Crossovers without arithmetic.** ✓ `APO` with `{"fastperiod":50,"slowperiod":200,"matype":"SMA"}` equals SMA50 − SMA200 exactly, so its sign *is* the golden/death-cross state and a sign change is the cross. PPO gives the same thing as a percentage of the slow MA, which is comparable across symbols.

## Trend strength and direction

| Name | Reads | Params | Outputs | Read it as |
|---|---|---|---|---|
| ADX | HLC | `{"timeperiod":14}` | `real` 0–100 | Strength only, not direction. <20 weak or ranging, >25 trending, a rising ADX means a strengthening trend. Wilder-smoothed. Unstable. Lookback 27 at 14. |
| PLUS_DI / MINUS_DI | HLC | 14 | `real` | Direction: +DI > −DI is bullish. Use with ADX. |
| DX, ADXR | HLC | 14 | `real` | DX is raw (noisy). ADXR is smoothed ADX. |
| AROON | HL | `{"timeperiod":25}` (default 14) | `aroondown`, `aroonup` 0–100 | Up > 70 and Down < 30 means an uptrend. |
| AROONOSC | HL | 25 | `real` −100…100 | Up − Down. The sign gives trend direction. |
| SUPERTREND | HLC | `{"timeperiod":10,"multiplier":3.0}` | `supertrend` (line), `trend` (+1/−1) | ✓ Band = hl2 ∓ multiplier×ATR (Wilder). ✓ `trend=+1` means the line is below price (uptrend). **TradingView's `direction` uses the opposite sign.** The first computed Bar is seeded as +1, so ignore it. |
| SAR | HL | `{"acceleration":0.02,"maximum":0.2}` | `real` | Below price means long, above means short. Flips are the signals. SAREXT gives separate long and short factors. |
| VORTEX | HLC | 14 | `plusvi`, `minusvi` | VI+ crossing above VI− is bullish. |
| VHF | C | 28 | `real` | Higher means trending, lower means congestion. Compare with the symbol's own history. |
| ER | C | 10 | `real` 0–1 | Kaufman efficiency: 1 is a straight line, near 0 is noise. |
| LINEARREG_SLOPE | C | 20–50 | `real` (price units per Bar) | Divide by price for a cross-symbol comparison. LINEARREG_ANGLE is in degrees but depends on price scale, so avoid comparing it across symbols. |
| HT_TRENDMODE | C | none | `integer` 1 trend / 0 cycle | Long warm-up. |

## Momentum and oscillators

| Name | Reads | Conventional params | Outputs / range | Notes |
|---|---|---|---|---|
| RSI | C | `{"timeperiod":14}` | `real` 0–100 | 70/30 (or 80/20 in strong trends). In an uptrend RSI tends to hold 40–80. Wilder smoothing, the same as TradingView. **Unstable**: send ≥150 Bars for RSI(14) parity. RSI(2) with 10/90 is a short-term mean-reversion variant. |
| STOCH | HLC | `{"fastk_period":14,"slowk_period":3,"slowk_matype":"SMA","slowd_period":3,"slowd_matype":"SMA"}` | `slowk`, `slowd` 0–100 | TA-Lib's default fastk is 5. Use 14 for the "standard" 14-3-3 slow stochastic. 80/20 thresholds. ✓ `slowk_period:1` gives the fast %K (the same as STOCHF `fastk`), which matches TradingView's default Stoch (14,1,3). |
| STOCHF | HLC | `{"fastk_period":14,"fastd_period":3,"fastd_matype":"SMA"}` | `fastk`, `fastd` | Unsmoothed %K. |
| STOCHRSI | C | `{"timeperiod":14,"fastk_period":14,"fastd_period":3,"fastd_matype":"SMA"}` | `fastk`, `fastd` 0–100 | ✓ TA-Lib's `fastk` is *raw*. **TradingView's Stoch RSI K equals TA-Lib `fastd`** with these params, and TV's D is a further SMA(3) of that. For exact TV parity, chain it: `RSI` → `STOCH` with high/low/close all mapped to `rsi.real` (`fastk 14, slowk 3, slowd 3`). |
| WILLR | HLC | 14 | `real` −100…0 | ✓ The range is negative. Above −20 is overbought, below −80 oversold. |
| CCI | HLC | 20 (default 14) | `real`, unbounded | ±100 are the conventional thresholds. TradingView defaults to 20. |
| MFI | HLCV | 14 | `real` 0–100 | A volume-weighted RSI. 80/20. |
| ULTOSC | HLC | `{"timeperiod1":7,"timeperiod2":14,"timeperiod3":28}` | 0–100 | 70/30, and divergence setups. |
| MACD | C | `{"fastperiod":12,"slowperiod":26,"signalperiod":9}` | `macd`, `macdsignal`, `macdhist` | EMA legs. ✓ Identical to MACDEXT with all three MA Types set to EMA. A hist sign change is the signal cross. Lookback 33. Unstable through its EMAs. |
| MACDEXT | C | give all six params | same | Its default MA Types are **SMA**, not EMA. Always set them. |
| MACDFIX | C | `{"signalperiod":9}` | same | Fixed 12/26. |
| APO / PPO | C | `{"fastperiod":12,"slowperiod":26,"matype":"EMA"}` | `real` | Fast MA − slow MA (PPO as %). Useful for any MA crossover. |
| MOM / ROC / ROCP / ROCR / ROCR100 | C | 10, or 20/63/126/252 for 1/3/6/12-month momentum on daily data | `real` | MOM is a price difference. ROC is %, ROCP a fraction, ROCR a ratio. ROC is the one to rank symbols by. |
| TRIX | C | 15–30 | `real` | 1-Bar ROC of a triple EMA. Lookback 88 at 30. |
| TSI | C | `{"firstperiod":25,"secondperiod":13}` | `real` about −100…100 | Double-smoothed momentum. Add a signal line by chaining EMA(7–13). |
| SMI | HLC | `{"timeperiod":13,"fastperiod":2,"slowperiod":25,"signalperiod":9}` (defaults) | `smi`, `smisignal` | Stochastic momentum index, about ±100. ±40 are common thresholds. |
| KDJ | HLC | `{"fastk_period":9,"slowk_period":3,"slowk_matype":"RMA","slowd_period":3,"slowd_matype":"RMA"}` | `k`, `d`, `j` | Common in Asian markets. J = 3K − 2D, which can leave 0–100. |
| CMO / CMOU | C | 14 | ±100 | Chande momentum. CMO is smoothed and unstable, CMOU unsmoothed. |
| AO / AC | HL | AO `{"fastperiod":5,"slowperiod":34}`, AC adds `"signalperiod":5` | `real` | ✓ AO = SMA5(hl2) − SMA34(hl2), as in Bill Williams. ✓ AC = AO − SMA5(AO). |
| BOP | OHLC | none | −1…1 | Balance of power. Usually smoothed by chaining SMA(14). |
| IMI | OC | 14 | 0–100 | Intraday momentum (RSI of open→close moves). |
| QSTICK | OC | 10 | `real` | Average (close − open). |
| DPO | C | 20 | `real` | ✓ **Trailing, not centred**: close[t − (N/2+1)] − SMA(N)[t]. No look-ahead, but it's lagged by construction. Use it for cycle length, not timing. |
| COPPOCK | C | `{"wmaperiod":10,"roc1period":14,"roc2period":11}` monthly | `real` | A long-term buy signal when it turns up below zero. Designed for monthly Bars. |
| ERI | HLC | 13 | `bullpower`, `bearpower` | ✓ bull = high − EMA13, bear = low − EMA13 (Elder Ray). |
| FOSC | C | 5–14 | % | Forecast oscillator: close vs the linear-regression forecast. |
| FRACTAL | HL | `{"leftbars":2,"rightbars":2}` | `swinghigh`, `swinglow` (100 / 0 flags) | ✓ The flag appears on the **confirmation Bar**, i.e. `rightbars` after the swing extreme. The swing price is `high[i − rightbars]` (or low). No repainting and no look-ahead, but it lags by `rightbars`. |
| WAD | HLC | none | cumulative | Williams A/D. Read the slope, not the level. |

## Volatility, bands, channels, stops

| Name | Reads | Params | Outputs | Notes |
|---|---|---|---|---|
| ATR | HLC | 14 | `real` (price units) | Wilder-smoothed true range, the same as TradingView's `ta.atr`. Unstable. Use it for stops (e.g. 2–3×ATR), sizing and targets. |
| NATR | HLC | 14 | % of close | ATR/close×100, comparable across symbols. |
| TRANGE | HLC | none | `real` | Single-Bar true range. |
| ADR | HL | 14 | `real` | ✓ SMA of (high − low). Ignores gaps, unlike ATR. |
| STDDEV / VAR | C | `{"timeperiod":20,"nbdev":1.0}` | `real` | ✓ **Population** stddev (ddof=0). Default period is 5. For return volatility, send log returns as a custom Series. |
| BBANDS | C | `{"timeperiod":20,"nbdevup":2.0,"nbdevdn":2.0,"matype":"SMA"}` | `upperband`, `middleband`, `lowerband` | ✓ Population stddev, which matches TradingView and pandas-ta. Compute %B = (close − lower)/(upper − lower) and bandwidth = (upper − lower)/middle client-side. |
| KC | HLC | `{"timeperiod":20,"atrperiod":10,"nbdev":2.0}` | 3 bands | ✓ Middle = **EMA(typical price)**, width = nbdev × ATR(atrperiod). TradingView's KC basis is EMA(*close*) by default, so the middle differs slightly and the width matches. |
| DONCHIAN | HL | `{"timeperiod":20}` | 3 bands | ✓ **Includes the current Bar.** A breakout test must compare close (or high) to the *previous* Bar's `upperband`, otherwise high > upper can never happen. |
| ACCBANDS | HLC | 20 | 3 bands | Headley acceleration bands. |
| SAR, SUPERTREND | see Trend | | | Trailing stops with built-in flip logic. |
| CVI | HL | `{"timeperiod":10,"rocperiod":10}` | % | Chaikin volatility: ROC of an EMA of the high−low range. A rising value means expanding ranges. |
| MASSI | HL | `{"fastperiod":9,"slowperiod":25}` | `real` | Mass index. A "reversal bulge" is above 27 then back below 26.5. |
| RVI | C | `{"timeperiod":14,"stddevperiod":10}` | 0–100 | Relative *Volatility* Index (Dorsey), **not** the Relative Vigor Index. Above 50 means volatility is rising on up moves. |

## Volume and money flow

Send `volume` only when one of these reads it. With intraday data, check that the volume units are consistent across the whole dataset.

| Name | Reads | Params | Output | Notes |
|---|---|---|---|---|
| OBV | CV | none | cumulative | Read the slope and divergence, never the level (it depends on the start Bar). Anchor it with a leading-null volume Series if you need a fixed start. |
| AD | HLCV | none | cumulative | Chaikin accumulation/distribution. Same caveat as OBV. |
| ADOSC | HLCV | `{"fastperiod":3,"slowperiod":10}` | `real` | EMA3(AD) − EMA10(AD). |
| CMF | HLCV | 20 | −1…1 | Above 0.05 means accumulation, below −0.05 distribution. |
| MFI | HLCV | 14 | 0–100 | See Momentum. |
| EFI | CV | 13 | `real` | Elder force index: EMA of Δclose × volume. |
| PVT, NVI, PVI | CV | none | cumulative | Price-volume trend, negative and positive volume index. NVI's classic rule compares it with its 255-Bar EMA (chain EMA). |
| PVO | V | `{"fastperiod":12,"slowperiod":26,"matype":"EMA"}` | % | PPO applied to volume. |
| RVOL | V | 20 | ratio | ✓ Volume ÷ mean of the **previous** N Bars (the current Bar is excluded). Above 2 is unusual activity. Null when the prior mean is 0. |
| MARKETFI | HLV | none | `real` | Bill Williams market facilitation (range/volume). |
| VWAP | HLCV | none | `real` | ✓ Typical price, **cumulative from the first non-null Bar and never reset**. For a session VWAP, send only that session's Bars, or anchor it with a leading-null volume Series via `input_mapping` (✓ verified). The same trick gives an anchored VWAP from any event Bar. |

## Statistics and relative performance

| Name | Reads | Params | Notes |
|---|---|---|---|
| CORREL | `series_a`, `series_b` | `{"timeperiod":20..60}` | Pearson r on whatever you send. **Send returns (e.g. ROCP chained, or computed client-side), not prices.** Correlating price levels of trending series gives spurious correlation. Map with `input_mapping` or send Series with those names. |
| BETA | `series_a`, `series_b` | `{"timeperiod":60}` (default 5) | ✓ Send **prices**: TA-Lib converts them to Bar-to-Bar returns internally. ✓ **`series_a` = benchmark, `series_b` = asset.** The result is the slope of the asset's returns on the benchmark's, and swapping them silently gives a different number. The two histories must be aligned Bar-for-Bar on the same dates. |
| LINEARREG / _INTERCEPT / _SLOPE / _ANGLE, TSF | C | 14–50 | Regression value at the last Bar, intercept, slope and angle. TSF projects one Bar ahead. |
| PERCENTRANK | C | `{"timeperiod":252}` | ✓ 0–100: the percentile of the current value within the window. Useful on NATR, bandwidth or RSI for regime-relative thresholds. |
| PERCENTILE | C | `{"timeperiod":N,"percentile":P}` | Rolling nearest-rank percentile. Gives adaptive thresholds for any chained Output. |
| AVGDEV | C | 14 | Mean absolute deviation. |

## Price transforms

`TYPPRICE` (HLC/3), `MEDPRICE` (HL/2), `WCLPRICE` (HLCC/4) and `AVGPRICE` (OHLC/4) each produce a Series to chain into another Indicator (e.g. SMA of typical price). `HA` produces Heikin-Ashi `haopen/hahigh/halow/haclose`. It is flagged unstable because `haopen` is recursive, but in practice it converges within a few dozen Bars. Use it for smoothed trend reads and pattern scans. **Never** use HA prices as fills or stop prices in a backtest.

## Cycle (Hilbert transform)

`HT_DCPERIOD`, `HT_DCPHASE`, `HT_PHASOR` (`inphase`, `quadrature`), `HT_SINE` (`sine`, `leadsine`) and `HT_TRENDMODE`. They take no parameters, have a lookback of 32–63, and a long unstable stretch, so send 300+ Bars. HT_DCPERIOD's output makes a good adaptive `timeperiod` for other Indicators (round it client-side, or feed it as `periods` into MAVP). An HT_SINE / leadsine cross gives cycle turns, but only when HT_TRENDMODE = 0.

## Candlestick patterns

There are 61 `CDL*` Indicators, all reading OHLC. Output: `integer`. ✓ `+100` bullish, `-100` bearish, `0` none, and `±200` for confirmed variants (CDLHIKKAKE, CDLHIKKAKEMOD). Some patterns are one-sided: CDLHAMMER only emits +100 and CDLHANGINGMAN only −100. TA-Lib judges "long body", "doji" and similar relative to the average of recent candles, so results depend on the preceding Bars as well as the pattern Bars.

Frequently used, grouped by kind:
- **Reversal, bullish/bearish pairs**: ENGULFING, HARAMI, HARAMICROSS, PIERCING / DARKCLOUDCOVER, MORNINGSTAR / EVENINGSTAR (`penetration` 0.3), MORNINGDOJISTAR / EVENINGDOJISTAR, 3WHITESOLDIERS / 3BLACKCROWS, 3INSIDE, 3OUTSIDE, KICKING, ABANDONEDBABY.
- **Single-candle**: HAMMER, INVERTEDHAMMER, HANGINGMAN, SHOOTINGSTAR, DOJI, DRAGONFLYDOJI, GRAVESTONEDOJI, LONGLEGGEDDOJI, MARUBOZU, SPINNINGTOP, BELTHOLD, TAKURI.
- **Continuation**: RISEFALL3METHODS, MATHOLD, TASUKIGAP, SEPARATINGLINES, 3LINESTRIKE.

Guidance:
- Batch every pattern you care about into one call and set `tail` to the window you're scanning. Report the name, timestamp and sign of each non-zero hit.
- Patterns are context-dependent. A bullish reversal pattern is only meaningful after a decline, so pair it with a trend or oscillator filter (e.g. RSI < 35, price below SMA20). On their own, most patterns carry little edge. Present them as observations, not signals.
- A HAMMER and a HANGINGMAN have the same shape. TA-Lib separates them by recent trend, so check that the context agrees.
- Doji-type patterns fire often on low-volatility instruments and on intraday data, so expect noise.

## Platform parity cheat-sheet

| Indicator | Matches TradingView when… | Watch out for |
|---|---|---|
| RSI, ATR, ADX/DMI | same period and ≥10× period of history | Values from a short history drift (Unstable Period). |
| EMA, MACD | same periods, long history | Both seed with an SMA. Early values differ. |
| BBANDS | `matype: SMA`, nbdev 2 | Population stddev on both platforms. ✓ |
| STOCH | `fastk 14, slowk 1, slowd 3` for TV's default (14,1,3) | The TA-Lib default fastk is 5. |
| Stoch RSI | TV K = TA-Lib STOCHRSI `fastd` | See the STOCHRSI row for the full chained equivalent. |
| SUPERTREND | same period and multiplier | ✓ The `trend` sign is **opposite** TV's `direction`. |
| KC | same period, ATR period and multiplier | The TA-Lib basis is EMA(typical price), TV's is EMA(close). |
| VWAP | send only the session's Bars (or anchor with leading nulls) | ✓ TA-Lib never resets. |
| CCI | `timeperiod: 20` | TA-Lib defaults to 14. |
| HMA | same period | Matches. |
