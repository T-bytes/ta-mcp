# Signals, validation and pitfalls

The server returns Indicator values. Everything after that (events, rules, rankings, backtests) happens on your side. This file covers doing it without fooling yourself.

## Contents
1. [Deriving events from Outputs](#deriving-events-from-outputs)
2. [Composing rules](#composing-rules)
3. [Look-ahead and repainting](#look-ahead-and-repainting)
4. [Data hygiene](#data-hygiene)
5. [Warm-up and stability](#warm-up-and-stability)
6. [Validating a rule](#validating-a-rule)
7. [Reproducibility checklist](#reproducibility-checklist)

---

## Deriving events from Outputs

Outputs contain `null`, so every helper has to skip Bars where an input is missing. Minimal Python you can adapt, whether in code or in reasoning:

```python
def crosses_above(a, b):
    """Indices i where a crossed above b between Bar i-1 and Bar i. b may be a scalar."""
    b = b if isinstance(b, list) else [b] * len(a)
    return [i for i in range(1, len(a))
            if None not in (a[i-1], a[i], b[i-1], b[i])
            and a[i-1] <= b[i-1] and a[i] > b[i]]

def crosses_below(a, b):
    b = b if isinstance(b, list) else [b] * len(a)
    return [i for i in range(1, len(a))
            if None not in (a[i-1], a[i], b[i-1], b[i])
            and a[i-1] >= b[i-1] and a[i] < b[i]]

def sign_changes(x):  # e.g. MACD hist, APO: +1 bullish flip, -1 bearish flip
    return [(i, 1 if x[i] > 0 else -1) for i in range(1, len(x))
            if None not in (x[i-1], x[i]) and (x[i-1] <= 0 < x[i] or x[i-1] >= 0 > x[i])]

def pct_b(close, upper, lower):  # 0 at the lower band, 1 at the upper
    return [None if None in (c, u, l) or u == l else (c - l) / (u - l)
            for c, u, l in zip(close, upper, lower)]

def bandwidth(upper, middle, lower):
    return [None if None in (u, m, l) or m == 0 else (u - l) / m
            for u, m, l in zip(upper, middle, lower)]
```

`close` here is your input Series, which is aligned index-for-index with the Outputs. With `tail`, slice the input to the same last N Bars.

Common events:

| Event | Test |
|---|---|
| MA crossover | `sign_changes(apo)`, or `crosses_above(fast, slow)` |
| MACD signal cross | `sign_changes(macdhist)` |
| Oscillator exits oversold | `crosses_above(rsi, 30)`, which is better than "RSI < 30" as an entry because it waits for a turn |
| Band touch or pierce | `close[i] < lower[i]`, then re-entry `crosses_above(close, lower)` |
| Channel breakout | `close[i] > upper[i-1]` (DONCHIAN includes the current Bar) |
| Trend flip | `trend[i] != trend[i-1]` for SUPERTREND, SAR crossing close |
| Squeeze fire | `squeeze_on[i-1] and not squeeze_on[i]` |
| Candlestick hit | `x[i] != 0` (sign gives direction, magnitude 200 means confirmed) |

**Divergence**, done carefully: find swing points with FRACTAL, whose flags land `rightbars` after the extreme. Compare two consecutive price swing highs with the oscillator's value *at the same swing Bars*. Bearish means price makes a higher high while the oscillator makes a lower high. It's subjective and noisy, so require a minimum Bar spacing (e.g. 5–60) and state the rule you used.

## Composing rules

- **Regime → setup → trigger → exit.** A regime filter (trend or range, from recipe 1) decides *which* setups are allowed, setups come from oscillators or bands, triggers come from a cross or a candle, and exits come from ATR, SUPERTREND or SAR stops or an opposite signal. Keep each layer to one Indicator.
- **Trend-following** (MA cross, breakouts, SUPERTREND) and **mean-reversion** (RSI extremes, %B) rules contradict each other in the same regime. Gate them by ADX, ER or VHF, not by voting.
- **Normalise before comparing across symbols.** Use NATR rather than ATR, ROC or PPO rather than MOM or APO, and slope ÷ price rather than raw slope or LINEARREG_ANGLE. PERCENTRANK over the symbol's own history makes thresholds adaptive (recipe 15).
- **Multi-timeframe.** Compute the higher timeframe in a separate call on resampled Bars, and use only *completed* higher-timeframe Bars when stepping through the lower timeframe (see below).

## Look-ahead and repainting

- **Act on the next Bar.** Outputs at Bar *t* use Bar *t*'s close. A signal at *t* can only be traded at *t+1*'s open (or *t*'s close if your execution model allows it). Shift signals by one Bar in backtests.
- **The last Bar may be incomplete.** If the data ends in a still-forming Bar (a live session, or today's daily candle before the close), its Indicator values will change. Drop it, or label the result as provisional.
- **FRACTAL** is confirmed `rightbars` Bars late. The flag sits on the confirmation Bar, so it's safe as-is. Just don't shift it back to the swing Bar in a backtest.
- **Higher-timeframe values.** A weekly Indicator "on Wednesday" must come from last week's completed Bar, not the week that ends Friday.
- **ZigZag-style or centred calculations** (e.g. a centred DPO from other libraries) use the future. TA-Lib's DPO is trailing, but don't recreate a centred one client-side.
- **Adjusted prices are rewritten** after every split or dividend. A backtest over adjusted data is fine, but live signals must be recomputed on the same basis.

## Data hygiene

- **Order and duplicates.** Oldest first, one Bar per timestamp. `prepare_inputs.py` enforces both.
- **Gaps** are rejected by the server. Market holidays aren't gaps: they're just absent rows. Real gaps (missing rows in a 24/7 crypto feed, or halts) need an explicit policy. Dropping keeps real prices but compresses time; forward-filling keeps time but invents flat Bars, which deflate ATR and volatility. State which you chose.
- **Splits and dividends.** Raw prices show false crashes at splits, which wreck ATR, BBANDS and returns. Use adjusted OHLC for anything spanning corporate actions, and scale all four prices by the same factor (`--adjusted` does this).
- **Volume** differs between sources (consolidated or primary exchange, shares or lots, base or quote currency in crypto). Don't mix sources inside one Series. Cumulative Indicators (OBV, AD, PVT, NVI) depend on where the Series starts, so compare their slopes, not their levels.
- **Intraday.** Session boundaries matter for VWAP (anchor it) and for gaps between sessions. Overnight gaps inflate the first Bar's true range, which is intended for ATR.
- **Aligning two instruments** (CORREL, BETA, relative strength): inner-join on timestamp before sending. Arrays of the same length with different dates give silent nonsense.
- **Survivorship.** Screens run over today's index members ignore the stocks that dropped out. Disclose it when back-testing screens.

## Warm-up and stability

- Discard the first `lookback` Bars (they're already null) **plus the Unstable Period** for recursive Indicators. A practical cutoff is `max(lookback) + 3×(longest period)` for analysis and `+10×` for parity with another platform.
- Chaining adds up: RSI(14) of OBV has OBV's lookback (0) plus RSI's. PERCENTRANK(252) of NATR(14) needs 266 Bars before its first value.
- The same Bar computed from a different start date can differ for unstable Indicators. Freeze the start date when results must be comparable between runs.

## Validating a rule

Treat any rule as a hypothesis until it has been tested:
1. Choose parameters on an in-sample period and report performance on a later out-of-sample period (or walk-forward).
2. Include costs (commission + slippage, at least a few bps per side for liquid equities, more for small caps and crypto).
3. Compare against buy-and-hold and against a random-entry baseline with the same exposure.
4. Report the number of trades, win rate, average win/loss, max drawdown and exposure, not just total return.
5. Remember multiple testing: a sweep of 50 parameter sets *will* produce a good-looking winner by chance.

ta-mcp doesn't backtest. Compute the Indicators here, then run the simulation in code (pandas, vectorbt, backtrader) or step through it carefully by hand for small samples.

## Reproducibility checklist

When handing results to a pipeline or a person, include:
- Symbol(s), data source, interval, first and last timestamp, Bar count
- Adjusted or raw prices, gap policy, whether the last Bar is complete
- Every Step exactly as sent (name + full params + input mapping)
- Which values fall inside the Unstable Period (provisional)
- Any client-side formulas (%B, crossovers, distance-from-MA)
