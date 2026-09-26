import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from ta_mcp.server import create_server

pytestmark = pytest.mark.anyio


def one_step(name, inputs, params=None, input_mapping=None, **options) -> dict:
    step = {"id": "s", "name": name}
    if params is not None:
        step["params"] = params
    if input_mapping is not None:
        step["input_mapping"] = input_mapping
    return {"inputs": inputs, "steps": [step], **options}


async def compute(client, **arguments):
    """Run one Step and return its result, with the batch's timestamps alongside."""
    result = await client.call_tool("compute_indicators", one_step(**arguments))
    content = result.structured_content
    return {**content["results"]["s"], "timestamps": content.get("timestamps")}


async def test_computes_an_indicator_aligned_with_the_input(client):
    result = await compute(
        client, name="SMA", inputs={"close": [1, 2, 3, 4, 5]}, params={"timeperiod": 3}
    )

    assert result["outputs"] == {"real": [None, None, 2.0, 3.0, 4.0]}
    assert result["lookback"] == 2


async def test_a_one_step_batch_computes_an_indicator(client):
    result = await client.call_tool(
        "compute_indicators",
        {
            "inputs": {"close": [1, 2, 3, 4, 5]},
            "steps": [{"id": "s", "name": "SMA", "params": {"timeperiod": 3}}],
        },
    )

    assert result.structured_content["results"] == {
        "s": {"name": "SMA", "outputs": {"real": [None, None, 2.0, 3.0, 4.0]}, "lookback": 2}
    }


async def test_omitted_params_use_talib_defaults(client):
    result = await compute(client, name="RSI", inputs={"close": list(range(1, 21))})

    assert result["lookback"] == 14


async def test_multiple_outputs_are_keyed_by_output_name(client):
    result = await compute(
        client,
        name="BBANDS",
        inputs={"close": [2, 4, 6]},
        params={"timeperiod": 3, "nbdevup": 1.0, "nbdevdn": 1.0},
    )

    # mean 4, population stddev sqrt(8/3)
    band = (8 / 3) ** 0.5
    assert result["outputs"] == {
        "upperband": [None, None, pytest.approx(4 + band)],
        "middleband": [None, None, 4.0],
        "lowerband": [None, None, pytest.approx(4 - band)],
    }


async def compute_error(client, **arguments) -> str:
    with pytest.raises(ToolError) as err:
        await client.call_tool("compute_indicators", one_step(**arguments))
    return str(err.value)


async def test_unknown_indicator_suggests_a_close_match(client):
    message = await compute_error(client, name="RSII", inputs={"close": [1, 2, 3]})

    assert "RSII" in message
    assert "RSI" in message.replace("RSII", "")


async def test_excluded_indicator_is_unknown(client):
    message = await compute_error(client, name="ADD", inputs={"high": [1], "low": [1]})

    assert "Unknown indicator 'ADD'" in message


async def test_unknown_parameter_lists_valid_parameters(client):
    message = await compute_error(
        client, name="SMA", inputs={"close": [1, 2, 3]}, params={"timeperod": 2}
    )

    assert "timeperod" in message
    assert "timeperiod (integer, default 30)" in message


async def test_wrongly_typed_parameter_lists_valid_parameters(client):
    message = await compute_error(
        client, name="BBANDS", inputs={"close": [1, 2, 3]}, params={"timeperiod": 2.5}
    )

    assert "timeperiod" in message
    assert "nbdevup (number, default 2.0)" in message


async def test_boolean_parameter_is_rejected(client):
    # Python treats True as 1; a period of true must not pass as a period of 1
    message = await compute_error(
        client, name="SMA", inputs={"close": [1, 2, 3]}, params={"timeperiod": True}
    )

    assert "Parameter 'timeperiod' must be an integer, got True" in message


async def test_parameter_error_for_an_indicator_without_parameters(client):
    message = await compute_error(
        client,
        name="OBV",
        inputs={"close": [1, 2, 3], "volume": [10, 20, 30]},
        params={"timeperiod": 5},
    )

    assert "Unknown parameter 'timeperiod'" in message
    assert "It takes no parameters." in message


async def test_missing_series_is_named(client):
    message = await compute_error(client, name="ATR", inputs={"close": [1, 2, 3]})

    assert "Missing series 'high', 'low'" in message
    assert "ATR reads high, low, close" in message


async def test_used_series_must_have_equal_length(client):
    message = await compute_error(
        client,
        name="ATR",
        inputs={"high": [3, 4, 5], "low": [1, 2], "close": [2, 3, 4]},
    )

    assert "same length" in message
    assert "high: 3, low: 2, close: 3" in message


async def test_ma_type_is_given_by_name(client):
    def ma(matype):
        return compute(
            client,
            name="MA",
            inputs={"close": [1, 2, 3, 10]},
            params={"timeperiod": 3, "matype": matype},
        )

    # EMA(3) seeds with SMA(1,2,3)=2, then 2 + 0.5*(10-2) = 6; SMA(2,3,10) = 5
    assert (await ma("EMA"))["outputs"]["real"][-1] == 6.0
    assert (await ma("SMA"))["outputs"]["real"][-1] == 5.0


async def test_ma_type_integer_is_rejected_with_the_valid_names(client):
    message = await compute_error(
        client, name="MA", inputs={"close": [1, 2, 3]}, params={"matype": 1}
    )

    assert "matype" in message
    assert "SMA, EMA, WMA" in message
    assert "RMA" in message


@pytest.mark.parametrize("matype", ["DISABLED", "DEFAULT"])
async def test_non_averaging_ma_types_are_rejected_and_not_listed(client, matype):
    message = await compute_error(
        client, name="MA", inputs={"close": [1, 2, 3]}, params={"matype": matype}
    )

    assert (
        "(SMA, EMA, WMA, DEMA, TEMA, TRIMA, KAMA, MAMA, T3, HMA, ZLEMA, RMA)" in message
    )


async def test_input_mapping_substitutes_a_series_for_a_default_series(client):
    result = await compute(
        client,
        name="SMA",
        inputs={"close": [100, 100, 100], "x": [1, 2, 3]},
        params={"timeperiod": 3},
        input_mapping={"close": "x"},
    )

    assert result["outputs"]["real"] == [None, None, 2.0]


async def test_input_mapping_to_an_absent_series_is_named(client):
    message = await compute_error(
        client, name="SMA", inputs={"close": [1, 2]}, input_mapping={"close": "obv"}
    )

    assert "Missing series 'obv'" in message


async def test_input_mapping_key_must_be_a_default_series(client):
    message = await compute_error(
        client, name="SMA", inputs={"x": [1, 2]}, input_mapping={"price": "x"}
    )

    assert "'price' is not a Default Series of SMA" in message
    assert "SMA reads close" in message


async def test_candlestick_signals_are_integers_with_null_warm_up(client):
    # 11 ordinary candles, then a doji: open == close inside a real range
    result = await compute(
        client,
        name="CDLDOJI",
        inputs={
            "haopen": [10] * 11 + [10],
            "hahigh": [11.5] * 11 + [11],
            "halow": [9.5] * 11 + [9],
            "haclose": [11] * 11 + [10],
        },
        input_mapping={"open": "haopen", "high": "hahigh", "low": "halow", "close": "haclose"},
    )

    signals = result["outputs"]["integer"]
    assert signals == [None] * 10 + [0, 100]
    assert isinstance(signals[-1], int)
    assert result["lookback"] == 10


async def test_pair_indicators_read_series_a_and_series_b(client):
    result = await compute(
        client,
        name="CORREL",
        inputs={"series_a": [1, 2, 3, 5, 8], "series_b": [3, 5, 7, 11, 17]},
        params={"timeperiod": 3},
    )

    assert result["outputs"]["real"] == [None, None, 1.0, 1.0, 1.0]


async def test_pair_indicators_do_not_read_high_and_low(client):
    message = await compute_error(
        client, name="BETA", inputs={"high": [1, 2, 3], "low": [1, 2, 3]}
    )

    assert "Missing series 'series_a', 'series_b'" in message


async def test_gap_in_a_read_series_is_rejected_with_its_position(client):
    message = await compute_error(
        client,
        name="SMA",
        inputs={"x": [1, 2, None, 4]},
        params={"timeperiod": 2},
        input_mapping={"close": "x"},
    )

    assert "Gap in series 'x' at index 2" in message


async def test_leading_nulls_are_trimmed_and_outputs_realigned(client):
    result = await compute(
        client, name="SMA", inputs={"close": [None, None, 1, 2, 3]}, params={"timeperiod": 2}
    )

    assert result["outputs"]["real"] == [None, None, None, 1.5, 2.5]
    assert result["lookback"] == 3


async def test_longest_leading_null_run_across_read_series_wins(client):
    # CORREL(2) of a perfectly linear pair: 1.0 once both Series have two real Bars
    result = await compute(
        client,
        name="CORREL",
        inputs={"series_a": [None, 1, 2, 3, 4], "series_b": [None, None, None, 6, 8]},
        params={"timeperiod": 2},
    )

    assert result["outputs"]["real"] == [None, None, None, None, 1.0]
    assert result["lookback"] == 4


async def test_integer_output_warm_up_starts_after_leading_nulls(client):
    candles = {
        "open": [None] * 3 + [10] * 11 + [10],
        "high": [None] * 3 + [11.5] * 11 + [11],
        "low": [None] * 3 + [9.5] * 11 + [9],
        "close": [None] * 3 + [11] * 11 + [10],
    }
    result = await compute(client, name="CDLDOJI", inputs=candles)

    assert result["outputs"]["integer"] == [None] * 13 + [0, 100]
    assert result["lookback"] == 13


async def test_series_not_read_are_ignored_even_with_gaps(client):
    result = await compute(
        client,
        name="SMA",
        inputs={"close": [1, 2, 3], "volume": [None, 5, None], "other": [1]},
        params={"timeperiod": 3},
    )

    assert result["outputs"]["real"] == [None, None, 2.0]


async def test_timestamps_are_returned_aligned_with_outputs(client):
    result = await compute(
        client,
        name="SMA",
        inputs={"close": [1, 2, 3]},
        params={"timeperiod": 2},
        timestamps=["2026-01-01", "2026-01-02", 1767398400],
    )

    assert result["timestamps"] == ["2026-01-01", "2026-01-02", 1767398400]


async def test_timestamps_must_match_the_number_of_bars(client):
    message = await compute_error(
        client, name="SMA", inputs={"close": [1, 2, 3]}, timestamps=["a", "b"]
    )

    assert "2 timestamps for 3 Bars" in message


async def test_tail_returns_only_the_last_bars(client):
    result = await compute(
        client,
        name="SMA",
        inputs={"close": [1, 2, 3, 4, 5]},
        params={"timeperiod": 3},
        timestamps=["d1", "d2", "d3", "d4", "d5"],
        tail=2,
    )

    assert result["outputs"]["real"] == [3.0, 4.0]
    assert result["timestamps"] == ["d4", "d5"]
    assert result["lookback"] == 2


async def test_tail_must_be_positive(client):
    message = await compute_error(client, name="SMA", inputs={"close": [1, 2]}, tail=0)

    assert "tail" in message


async def test_precision_rounds_floats_to_decimal_places(client):
    result = await compute(
        client, name="SMA", inputs={"close": [1, 2, 2]}, params={"timeperiod": 3}, precision=2
    )

    assert result["outputs"]["real"] == [None, None, 1.67]


async def test_precision_leaves_candlestick_signals_alone(client):
    result = await compute(
        client,
        name="CDLDOJI",
        inputs={
            "open": [10] * 11 + [10],
            "high": [11.5] * 11 + [11],
            "low": [9.5] * 11 + [9],
            "close": [11] * 11 + [10],
        },
        precision=0,
        tail=1,
    )

    assert result["outputs"]["integer"] == [100]


async def test_bar_cap_rejects_longer_series():
    async with Client(create_server(max_bars=5)) as capped:
        await compute(capped, name="SMA", inputs={"close": [1] * 5}, params={"timeperiod": 2})
        message = await compute_error(
            capped, name="SMA", inputs={"close": [1] * 6}, params={"timeperiod": 2}
        )

    assert "6 Bars exceeds the limit of 5" in message


async def test_whole_number_is_accepted_for_a_decimal_parameter(client):
    result = await compute(
        client,
        name="BBANDS",
        inputs={"close": [2, 4, 6]},
        params={"timeperiod": 3, "nbdevup": 1, "nbdevdn": 1},
    )

    # mean 4, population stddev sqrt(8/3)
    assert result["outputs"]["upperband"] == [None, None, pytest.approx(4 + (8 / 3) ** 0.5)]


async def test_out_of_range_parameter_lists_valid_parameters(client):
    message = await compute_error(
        client, name="SMA", inputs={"close": [1, 2, 3]}, params={"timeperiod": -5}
    )

    assert "out of range" in message
    assert "timeperiod (integer, default 30)" in message


async def batch(client, **arguments):
    result = await client.call_tool("compute_indicators", arguments)
    return result.structured_content


async def batch_error(client, **arguments) -> str:
    with pytest.raises(ToolError) as err:
        await client.call_tool("compute_indicators", arguments)
    return str(err.value)


async def test_steps_share_one_set_of_series(client):
    result = await batch(
        client,
        inputs={"close": [1, 2, 3, 4, 5]},
        steps=[
            {"id": "fast", "name": "SMA", "params": {"timeperiod": 2}},
            {"id": "slow", "name": "SMA", "params": {"timeperiod": 4}},
        ],
    )

    assert result["results"]["fast"]["outputs"]["real"] == [None, 1.5, 2.5, 3.5, 4.5]
    assert result["results"]["slow"]["outputs"]["real"] == [None, None, None, 2.5, 3.5]


async def test_a_step_reads_an_earlier_steps_output(client):
    result = await batch(
        client,
        inputs={"close": [1, 2, 3, 4, 5]},
        steps=[
            {"id": "a", "name": "SMA", "params": {"timeperiod": 2}},
            {
                "id": "b",
                "name": "SMA",
                "params": {"timeperiod": 2},
                "input_mapping": {"close": "a.real"},
            },
        ],
    )

    # a = [_, 1.5, 2.5, 3.5, 4.5]; b averages consecutive pairs of a
    assert result["results"]["b"]["outputs"]["real"] == [None, None, 2.0, 3.0, 4.0]
    assert result["results"]["b"]["lookback"] == 2


def sma_of_sma():
    return [
        {"id": "a", "name": "SMA", "params": {"timeperiod": 2}},
        {
            "id": "b",
            "name": "SMA",
            "params": {"timeperiod": 2},
            "input_mapping": {"close": "a.real"},
        },
    ]


async def test_chained_steps_read_unrounded_outputs(client):
    result = await batch(
        client, inputs={"close": [1, 2, 5]}, steps=sma_of_sma(), precision=0
    )

    # a = [_, 1.5, 3.5] so b = 2.5, rounded half-to-even to 2.0. Reading a rounded
    # a = [_, 2, 4] would give 3.0.
    assert result["results"]["b"]["outputs"]["real"] == [None, None, 2.0]


async def test_chained_steps_read_the_full_history_under_tail(client):
    result = await batch(
        client, inputs={"close": [1, 2, 3, 4, 5]}, steps=sma_of_sma(), tail=1
    )

    assert result["results"]["a"]["outputs"]["real"] == [4.5]
    assert result["results"]["b"]["outputs"]["real"] == [4.0]


async def test_candlestick_warm_up_is_a_leading_null_run_when_chained(client):
    doji = {
        "open": [10] * 11 + [10],
        "high": [11.5] * 11 + [11],
        "low": [9.5] * 11 + [9],
        "close": [11] * 11 + [10],
    }
    result = await batch(
        client,
        inputs=doji,
        steps=[
            {"id": "cdl", "name": "CDLDOJI"},
            {
                "id": "avg",
                "name": "SMA",
                "params": {"timeperiod": 2},
                "input_mapping": {"close": "cdl.integer"},
            },
        ],
    )

    # signals are [_]*10 + [0, 100]; warm-up zeros read as real would give 0.0 at index 10
    assert result["results"]["avg"]["outputs"]["real"] == [None] * 11 + [50.0]
    assert result["results"]["avg"]["lookback"] == 11


async def test_an_excluded_step_is_not_returned_but_can_be_chained(client):
    result = await batch(
        client,
        inputs={"close": [1, 2, 3, 4, 5]},
        steps=[
            {"id": "a", "name": "SMA", "params": {"timeperiod": 2}, "include": False},
            {
                "id": "b",
                "name": "SMA",
                "params": {"timeperiod": 2},
                "input_mapping": {"close": "a.real"},
            },
        ],
    )

    assert list(result["results"]) == ["b"]
    assert result["results"]["b"]["outputs"]["real"] == [None, None, 2.0, 3.0, 4.0]


async def test_reading_a_later_step_is_rejected_with_the_reading_step_named(client):
    message = await batch_error(
        client,
        inputs={"close": [1, 2, 3]},
        steps=[
            {"id": "a", "name": "SMA", "params": {"timeperiod": 2}},
            {"id": "b", "name": "SMA", "input_mapping": {"close": "c.real"}},
            {"id": "c", "name": "SMA", "params": {"timeperiod": 2}},
        ],
    )

    assert "Step 'b'" in message
    assert "Missing series 'c.real'" in message


async def test_step_errors_start_with_the_step_id(client):
    message = await batch_error(
        client, inputs={"close": [1, 2, 3]}, steps=[{"id": "x", "name": "RSII"}]
    )

    assert message.startswith("Step 'x': Unknown indicator 'RSII'")


async def test_step_ids_must_be_unique(client):
    message = await batch_error(
        client,
        inputs={"close": [1, 2, 3]},
        steps=[{"id": "a", "name": "SMA"}, {"id": "a", "name": "EMA"}],
    )

    assert "Step id 'a' is used more than once" in message


async def test_step_ids_cannot_contain_a_dot(client):
    message = await batch_error(
        client, inputs={"close": [1, 2, 3]}, steps=[{"id": "sma.fast", "name": "SMA"}]
    )

    assert "Step id 'sma.fast'" in message
    assert "'.'" in message


async def test_series_names_may_contain_a_dot(client):
    result = await batch(
        client,
        inputs={"BTC.close": [1, 2, 3]},
        steps=[
            {
                "id": "a",
                "name": "SMA",
                "params": {"timeperiod": 2},
                "input_mapping": {"close": "BTC.close"},
            }
        ],
    )

    assert result["results"]["a"]["outputs"]["real"] == [None, 1.5, 2.5]


async def test_a_step_output_cannot_replace_an_input_series(client):
    message = await batch_error(
        client,
        inputs={"close": [1, 2, 3], "a.real": [9, 9, 9]},
        steps=[{"id": "a", "name": "SMA", "params": {"timeperiod": 2}}],
    )

    assert "Step 'a'" in message
    assert "'a.real'" in message
    assert "rename" in message


async def test_step_cap_rejects_more_steps():
    def steps(n):
        return [{"id": f"s{i}", "name": "SMA", "params": {"timeperiod": 2}} for i in range(n)]

    async with Client(create_server(max_bars=10, max_steps=2)) as capped:
        await batch(capped, inputs={"close": [1, 2, 3]}, steps=steps(2))
        message = await batch_error(capped, inputs={"close": [1, 2, 3]}, steps=steps(3))

    assert "3 Steps exceeds the limit of 2" in message


async def test_at_least_one_step_is_required(client):
    message = await batch_error(client, inputs={"close": [1, 2, 3]}, steps=[])

    assert "steps" in message


async def test_reading_a_later_step_explains_what_can_be_read(client):
    message = await batch_error(
        client,
        inputs={"close": [1, 2, 3]},
        steps=[
            {"id": "a", "name": "SMA", "params": {"timeperiod": 2}},
            {"id": "b", "name": "SMA", "input_mapping": {"close": "c.real"}},
            {"id": "c", "name": "SMA", "params": {"timeperiod": 2}},
        ],
    )

    assert "A Step reads only earlier Steps' Outputs" in message
    assert "Available: 'a.real'" in message
