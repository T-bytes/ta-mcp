"""Every Catalogue Indicator, through MCP, matches TA-Lib called directly."""

import math

import numpy as np
import pytest
import talib
from talib import abstract

pytestmark = pytest.mark.anyio

EXCLUDED = {"Math Operators", "Math Transform"}
CATALOGUE = [
    name
    for group, names in talib.get_function_groups().items()
    if group not in EXCLUDED
    for name in names
]


def synthetic_bars(n: int = 300) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(20260926)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    open_ = np.concatenate([[close[0]], close[:-1]]) * (1 + rng.normal(0, 0.002, n))
    spread = np.abs(rng.normal(0, 0.005, n)) * close
    return {
        "open": open_,
        "high": np.maximum(open_, close) + spread,
        "low": np.minimum(open_, close) - spread,
        "close": close,
        "volume": rng.integers(1_000, 100_000, n).astype(np.float64),
        "periods": rng.integers(2, 30, n).astype(np.float64),
        "series_a": close,
        "series_b": 50 * np.exp(np.cumsum(rng.normal(0, 0.01, n))),
    }


BARS = synthetic_bars()


def expected_outputs(name: str) -> dict[str, list]:
    function = abstract.Function(name)
    inputs = dict(BARS)
    if name in ("CORREL", "BETA"):
        # TA-Lib reads high/low for these; the server's Default Series are series_a/b
        inputs |= {"high": BARS["series_a"], "low": BARS["series_b"]}
    raw = function(inputs)
    columns = raw if isinstance(raw, list) else [raw]
    return {
        output: [
            None if i < function.lookback or not math.isfinite(v) else v
            for i, v in enumerate(column.tolist())
        ]
        for output, column in zip(function.output_names, columns)
    }


def test_catalogue_is_the_eight_analysis_groups():
    assert len(CATALOGUE) == 174


@pytest.mark.parametrize("name", CATALOGUE)
async def test_indicator_matches_talib(client, name):
    result = await client.call_tool(
        "compute_indicators",
        {
            "inputs": {k: v.tolist() for k, v in BARS.items()},
            "steps": [{"id": "s", "name": name}],
        },
    )

    assert result.structured_content["results"]["s"]["outputs"] == expected_outputs(name)
