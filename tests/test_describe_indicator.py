import pytest
from fastmcp.exceptions import ToolError

pytestmark = pytest.mark.anyio


async def describe(client, *names):
    result = await client.call_tool("describe_indicator", {"names": list(names)})
    return {d["name"]: d for d in result.structured_content["indicators"]}


async def test_describes_each_requested_indicator(client):
    described = await describe(client, "BBANDS", "CDLDOJI", "CORREL", "EMA")

    assert list(described) == ["BBANDS", "CDLDOJI", "CORREL", "EMA"]


async def test_description_covers_series_parameters_outputs_and_lookback(client):
    bbands = (await describe(client, "BBANDS"))["BBANDS"]

    assert bbands["display_name"] == "Bollinger Bands"
    assert bbands["group"] == "Overlap Studies"
    assert bbands["default_series"] == ["close"]
    assert bbands["parameters"][0] == {
        "name": "timeperiod",
        "type": "integer",
        "default": 20,
        "description": "Time period",
        "choices": None,
    }
    assert [o["name"] for o in bbands["outputs"]] == ["upperband", "middleband", "lowerband"]
    assert bbands["outputs"][0]["flags"] == ["Values represent an upper limit"]
    assert bbands["lookback"] == 19


async def test_ma_type_parameter_lists_names(client):
    matype = next(
        p for p in (await describe(client, "BBANDS"))["BBANDS"]["parameters"]
        if p["name"] == "matype"
    )

    assert matype["type"] == "ma_type"
    assert matype["default"] == "SMA"
    assert matype["choices"] == [
        "SMA", "EMA", "WMA", "DEMA", "TEMA", "TRIMA",
        "KAMA", "MAMA", "T3", "HMA", "ZLEMA", "RMA",
    ]  # fmt: skip


async def test_pair_indicators_read_series_a_and_series_b(client):
    correl = (await describe(client, "CORREL"))["CORREL"]

    assert correl["default_series"] == ["series_a", "series_b"]


async def test_notes_flag_unstable_periods_and_candlestick_signals(client):
    described = await describe(client, "EMA", "CDLDOJI", "SMA")

    assert any("Unstable Period" in n for n in described["EMA"]["notes"])
    assert any("Candlestick Signal" in n for n in described["CDLDOJI"]["notes"])
    assert described["SMA"]["notes"] == []


async def test_unknown_name_suggests_a_close_match(client):
    with pytest.raises(ToolError) as err:
        await describe(client, "BBAND")

    assert "Did you mean: BBANDS" in str(err.value)
