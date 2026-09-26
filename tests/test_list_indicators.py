import pytest
from fastmcp.exceptions import ToolError

pytestmark = pytest.mark.anyio


async def test_lists_the_catalogue_without_excluded_groups(client):
    result = await client.call_tool("list_indicators", {})
    indicators = result.structured_content["indicators"]
    by_name = {i["name"]: i for i in indicators}

    assert len(indicators) == 174
    assert by_name["RSI"] == {
        "name": "RSI",
        "display_name": "Relative Strength Index",
        "group": "Momentum Indicators",
    }
    assert "ADD" not in by_name
    assert "SIN" not in by_name


async def test_filters_by_group(client):
    result = await client.call_tool("list_indicators", {"group": "Volatility Indicators"})
    names = {i["name"] for i in result.structured_content["indicators"]}

    assert names == {"ADR", "ATR", "CVI", "MASSI", "NATR", "RVI", "TRANGE"}


async def test_unknown_group_lists_valid_groups(client):
    with pytest.raises(ToolError) as err:
        await client.call_tool("list_indicators", {"group": "Math Operators"})

    message = str(err.value)
    assert "Math Operators" in message
    assert "Momentum Indicators" in message
    assert "Pattern Recognition" in message
