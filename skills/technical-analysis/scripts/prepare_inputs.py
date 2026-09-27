#!/usr/bin/env python3
"""Turn an OHLCV file into the `inputs` / `timestamps` payload for ta-mcp's compute_indicators.

Reads CSV (any delimiter csv.Sniffer recognises) or JSON (a list of row objects, or an
object of equal-length column arrays). Column names are matched case-insensitively,
with common aliases (Date/Datetime/Time/Timestamp, Adj Close, Vol...).

Sorts oldest-first, drops duplicate timestamps (keeping the last), applies a gap policy,
optionally switches to split/dividend-adjusted prices, keeps the last N Bars, and prints
compact JSON {"inputs": {...}, "timestamps": [...]} to stdout. A summary goes to stderr.

Examples:
  prepare_inputs.py AAPL.csv --bars 400 --fields open,high,low,close,volume
  prepare_inputs.py btc.json --gaps ffill --decimals 2 --out payload.json
  prepare_inputs.py SPY.csv --fields close --rename close=bench --bars 300
"""

import argparse
import csv
import json
import math
import sys
from datetime import datetime

ALIASES = {
    "timestamp": ["timestamp", "date", "datetime", "time", "t", "open_time", "opentime"],
    "open": ["open", "o"],
    "high": ["high", "h"],
    "low": ["low", "l"],
    "close": ["close", "c", "last", "price"],
    "adj_close": ["adj close", "adj_close", "adjclose", "adjusted close", "adjusted_close"],
    "volume": ["volume", "vol", "v"],
}
PRICE_FIELDS = ("open", "high", "low", "close")


def parse_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    text = str(value).strip().replace(",", "")
    if text in ("", "null", "None", "NaN", "nan", "-", "N/A"):
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def sort_key(ts):
    """Numbers sort numerically, ISO-ish strings chronologically, anything else as text."""
    number = parse_number(ts)
    if number is not None:
        return (0, number, "")
    try:
        return (0, datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp(), "")
    except ValueError:
        return (1, 0.0, str(ts))


def load_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        text = f.read()
    if path.lower().endswith(".json") or text.lstrip()[:1] in "[{":
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("data", data)
        if isinstance(data, dict):  # columnar: {"close": [...], ...}
            keys = list(data)
            return [dict(zip(keys, values)) for values in zip(*data.values())]
        return data
    dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    return list(csv.DictReader(text.splitlines(), dialect=dialect))


def map_columns(header):
    lowered = {h.strip().lower(): h for h in header}
    mapping = {}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                mapping[field] = lowered[alias]
                break
    return mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="CSV or JSON file with OHLCV rows")
    parser.add_argument("--fields", default="open,high,low,close,volume",
                        help="Series to emit (default: all of OHLCV that exist). Send only what your Steps read.")
    parser.add_argument("--bars", type=int, help="Keep only the last N Bars (after cleaning)")
    parser.add_argument("--start", help="Drop Bars with timestamp before this (compared as the file's text)")
    parser.add_argument("--end", help="Drop Bars with timestamp after this")
    parser.add_argument("--gaps", choices=["drop", "ffill", "error"], default="drop",
                        help="Rows with a missing value in an emitted field: drop the row (default), forward-fill "
                             "(prices from the previous close, volume 0), or fail")
    parser.add_argument("--adjusted", action="store_true",
                        help="Scale open/high/low/close by adj_close/close so all four are adjusted")
    parser.add_argument("--decimals", type=int, help="Round values to this many decimals to save tokens")
    parser.add_argument("--rename", action="append", default=[], metavar="OLD=NEW",
                        help="Emit a Series under another name, e.g. close=bench")
    parser.add_argument("--no-timestamps", action="store_true", help="Omit the timestamps array")
    parser.add_argument("--out", help="Write JSON here instead of stdout")
    args = parser.parse_args()

    rows = load_rows(args.path)
    if not rows:
        sys.exit("No rows found.")
    columns = map_columns(rows[0].keys())
    if "timestamp" not in columns:
        sys.exit(f"No timestamp/date column found among: {', '.join(rows[0].keys())}")

    wanted = [f.strip().lower() for f in args.fields.split(",") if f.strip()]
    fields = [f for f in wanted if f in columns]
    missing = [f for f in wanted if f not in columns]
    if missing and args.fields != parser.get_default("fields"):
        sys.exit(f"Missing columns for: {', '.join(missing)}. Found: {', '.join(rows[0].keys())}")
    if args.adjusted and "adj_close" not in columns:
        sys.exit("--adjusted needs an Adj Close column.")

    # Parse, then sort oldest-first and de-duplicate on timestamp (last row wins).
    parsed = {}
    for row in rows:
        ts = row.get(columns["timestamp"])
        if ts is None or str(ts).strip() == "":
            continue
        ts = ts.strip() if isinstance(ts, str) else ts
        record = {f: parse_number(row.get(columns[f])) for f in fields}
        if args.adjusted:
            close, adj = parse_number(row.get(columns["close"])), parse_number(row.get(columns["adj_close"]))
            factor = adj / close if close and adj is not None else None
            for f in PRICE_FIELDS:
                value = record.get(f)
                if f in record:
                    record[f] = value * factor if value is not None and factor is not None else None
        parsed[ts] = record
    duplicates = len(rows) - len(parsed)
    ordered = sorted(parsed.items(), key=lambda item: sort_key(item[0]))
    if args.start:
        ordered = [(t, r) for t, r in ordered if str(t) >= args.start]
    if args.end:
        ordered = [(t, r) for t, r in ordered if str(t) <= args.end]

    # Gap policy. Leading rows with gaps are always dropped so the output starts clean.
    kept, dropped, filled, previous = [], 0, 0, None
    for ts, record in ordered:
        gaps = [f for f in fields if record[f] is None]
        if gaps:
            if args.gaps == "error":
                sys.exit(f"Missing {', '.join(gaps)} at {ts}. Use --gaps drop or --gaps ffill.")
            if args.gaps == "drop" or previous is None:
                dropped += 1
                continue
            for f in gaps:
                record[f] = 0.0 if f == "volume" else previous.get("close", previous[f])
            filled += 1
        kept.append((ts, record))
        previous = record
    if args.bars:
        kept = kept[-args.bars:]
    if not kept:
        sys.exit("No Bars left after cleaning.")

    def fmt(value):
        if args.decimals is not None:
            value = round(value, args.decimals)
        return int(value) if value.is_integer() else value

    renames = dict(pair.split("=", 1) for pair in args.rename)
    inputs = {renames.get(f, f): [fmt(r[f]) for _, r in kept] for f in fields}
    payload: dict[str, object] = {"inputs": inputs}
    if not args.no_timestamps:
        payload["timestamps"] = [t for t, _ in kept]
    text = json.dumps(payload, separators=(",", ":"))

    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    else:
        print(text)
    print(
        f"{len(kept)} Bars, {kept[0][0]} → {kept[-1][0]}; series: {', '.join(inputs)}; "
        f"duplicates removed: {duplicates}; gap rows dropped: {dropped}; forward-filled: {filled}; "
        f"prices: {'adjusted' if args.adjusted else 'as in file'}; ~{len(text) // 4} tokens",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
