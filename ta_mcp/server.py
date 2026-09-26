"""The MCP server and its tools."""

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from ta_mcp.catalogue import GROUPS, INDICATORS, describe
from ta_mcp.compute import compute
from ta_mcp.models import (
    BatchResult,
    IndicatorDescriptions,
    IndicatorList,
    IndicatorSummary,
    Step,
    Timestamp,
)
from ta_mcp.settings import DEFAULT_MAX_STEPS

INSTRUCTIONS = """\
Technical-analysis calculator backed by TA-Lib. You supply the price data; nothing is
fetched or remembered between calls. Typical flow: list_indicators to find a name,
describe_indicator for the Series it reads and its Parameters, then compute_indicators.
Send the Series once and list every Indicator you need as a Step of one call. Outputs
are aligned Bar-for-Bar with your input, with null for the lookback period. Chain
Indicators within a call: a Step reads an earlier Step's Output as '<id>.<output>'
(e.g. input_mapping {'close': 'obv.real'}); set include=false on Steps you only chain."""

PURE = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def create_server(max_bars: int, max_steps: int = DEFAULT_MAX_STEPS) -> FastMCP:
    mcp = FastMCP("ta-mcp", instructions=INSTRUCTIONS)

    @mcp.tool(annotations=PURE)
    def list_indicators(
        group: Annotated[
            str | None,
            Field(description=f"Only list this Group. One of: {', '.join(GROUPS)}."),
        ] = None,
    ) -> IndicatorList:
        """List the Indicators this server can compute (name, display name, Group)."""
        if group is not None and group not in GROUPS:
            raise ToolError(f"Unknown group {group!r}. Valid groups: {', '.join(GROUPS)}.")
        return IndicatorList(
            indicators=[
                IndicatorSummary(
                    name=name, display_name=info["display_name"], group=info["group"]
                )
                for name, info in INDICATORS.items()
                if group is None or info["group"] == group
            ]
        )

    @mcp.tool(annotations=PURE)
    def describe_indicator(
        names: Annotated[
            list[str], Field(description="Indicator names, e.g. ['RSI', 'BBANDS'].")
        ],
    ) -> IndicatorDescriptions:
        """Describe Indicators: the Default Series each reads, its Parameters (with
        defaults and MA Type choices), its Outputs, its lookback and any caveats."""
        return IndicatorDescriptions(indicators=[describe(n) for n in names])

    @mcp.tool(annotations=PURE)
    def compute_indicators(
        inputs: Annotated[
            dict[str, list[float | None]],
            Field(
                description="Named Series of equal length, oldest Bar first, e.g. "
                "{'close': [...], 'volume': [...]}. Series no Step reads are ignored. "
                "Leading nulls are allowed; nulls after the first value are not."
            ),
        ],
        steps: Annotated[
            list[Step],
            Field(
                min_length=1,
                description="Indicators to compute over the inputs, run in order. A Step "
                "reads an earlier Step's Output as a Series named '<id>.<output>'.",
            ),
        ],
        timestamps: Annotated[
            list[Timestamp] | None,
            Field(description="Optional label per Bar, returned alongside the Outputs."),
        ] = None,
        tail: Annotated[
            int | None,
            Field(ge=1, description="Return only the last N Bars of each Output."),
        ] = None,
        precision: Annotated[
            int | None,
            Field(ge=0, description="Round float Outputs to this many decimal places."),
        ] = None,
    ) -> BatchResult:
        """Compute Indicators over one shared set of Series. Returns each Step's Outputs
        aligned with the input (null during the lookback) and its lookback length."""
        return compute(inputs, steps, timestamps, tail, precision, max_bars, max_steps)

    return mcp
