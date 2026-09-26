"""The Catalogue: TA-Lib Indicators exposed by the server, with their metadata."""

import difflib
from typing import Literal

import talib
from fastmcp.exceptions import ToolError
from talib import _ta_lib, abstract

from ta_mcp.models import IndicatorDescription, OutputInfo, ParameterInfo

EXCLUDED_GROUPS = frozenset({"Math Operators", "Math Transform"})

GROUPS: dict[str, list[str]] = {
    group: names
    for group, names in talib.get_function_groups().items()
    if group not in EXCLUDED_GROUPS
}

# TA-Lib's MA Type names, ordered by their integer value. DISABLED (identity) and
# DEFAULT (the function's own default) aren't moving averages, so they're left out.
EXCLUDED_MA_TYPES = frozenset({"DISABLED", "DEFAULT"})

MA_TYPES: dict[str, int] = dict(
    sorted(
        (
            (n, getattr(talib.MA_Type, n))
            for n in dir(talib.MA_Type)
            if n.isupper() and n not in EXCLUDED_MA_TYPES
        ),
        key=lambda item: item[1],
    )
)

INDICATORS: dict[str, dict] = {
    name: abstract.Function(name).info  # type: ignore
    for names in GROUPS.values()
    for name in names
}


def lookup(name: str) -> dict:
    """The Indicator's metadata, or a ToolError suggesting close matches."""
    if name in INDICATORS:
        return INDICATORS[name]
    suggestions = difflib.get_close_matches(name.upper(), INDICATORS, n=3)
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    raise ToolError(f"Unknown indicator {name!r}.{hint} Use list_indicators to browse.")


def _kind(default) -> Literal["integer", "number"]:
    return "integer" if isinstance(default, int) else "number"


def validate_params(name: str, params: dict) -> dict:
    """Params checked against the Indicator's Parameters, or a ToolError listing them."""
    defaults = INDICATORS[name]["parameters"]
    resolved = {}
    for key, value in params.items():
        if key not in defaults:
            problem = f"Unknown parameter {key!r}"
        elif is_ma_type(key):
            if isinstance(value, str) and value in MA_TYPES:
                resolved[key] = MA_TYPES[value]
                continue
            problem = (
                f"Parameter {key!r} must be an MA Type name ({', '.join(MA_TYPES)}), "
                f"got {value!r}"
            )
        elif not _fits(defaults[key], value):
            problem = f"Parameter {key!r} must be {_article(defaults[key])}, got {value!r}"
        else:
            resolved[key] = int(value) if isinstance(defaults[key], int) else float(value)
            continue
        raise ToolError(f"{problem} for {name}. {describe_params(name)}")
    return resolved


def is_ma_type(parameter: str) -> bool:
    return parameter.endswith("matype")


def _fits(default, value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(default, int):
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    return isinstance(value, (int, float))


def _article(default) -> str:
    return "an integer" if isinstance(default, int) else "a number"


def describe_params(name: str) -> str:
    """The Indicator's Parameters, with types and defaults, for error messages."""
    defaults = INDICATORS[name]["parameters"]
    if not defaults:
        return "It takes no parameters."
    listed = ", ".join(
        f"{k} (MA Type name, default {_ma_type_name(v)})"
        if is_ma_type(k)
        else f"{k} ({_kind(v)}, default {v})"
        for k, v in defaults.items()
    )
    return f"Valid parameters: {listed}."


# CORREL and BETA take any two Series; TA-Lib's high/low defaults would read as price bars.
PAIR_SLOTS = {"price0": "series_a", "price1": "series_b"}


def input_names(name: str) -> dict[str, str | list[str]]:
    """TA-Lib's input slots mapped to the Default Series that fill them."""
    return {
        slot: PAIR_SLOTS[slot] if slot in PAIR_SLOTS else series
        for slot, series in INDICATORS[name]["input_names"].items()
    }


def default_series(name: str) -> list[str]:
    """The Default Series the Indicator reads, in TA-Lib's order."""
    series = []
    for value in input_names(name).values():
        series.extend(value if isinstance(value, list) else [value])
    return series


def _ma_type_name(value: int) -> str:
    return next(n for n, v in MA_TYPES.items() if v == value)


NOTES = {
    "Function has an unstable period": (
        "Has an Unstable Period: values just after the lookback depend on how much"
        " history is supplied. Supply several times the timeperiod of Bars."
    ),
    "Output is a candlestick": (
        "Output is a Candlestick Signal: positive is bullish, negative bearish, 0 no"
        " pattern. A few patterns use 200/-200 to mark a confirmed signal."
    ),
    "Output can be NaN or infinite": "Output can be undefined for some Bars (returned as null).",
}


def describe(name: str) -> IndicatorDescription:
    info = lookup(name)
    return IndicatorDescription(
        name=name,
        display_name=info["display_name"],
        group=info["group"],
        default_series=default_series(name),
        parameters=[
            _parameter_info(name, i, key, default)
            for i, (key, default) in enumerate(info["parameters"].items())
        ],
        outputs=[
            OutputInfo(name=output, flags=flags)
            for output, flags in info["output_flags"].items()
        ],
        lookback=abstract.Function(name).lookback,  # type: ignore
        notes=[NOTES[f] for f in info["function_flags"] or [] if f in NOTES],
    )


def _parameter_info(name: str, index: int, key: str, default) -> ParameterInfo:
    # Help text is only reachable through TA-Lib's private metadata call.
    info = _ta_lib._ta_getOptInputParameterInfo(name.encode(), index)  # type: ignore
    help_text = info["help"]
    if is_ma_type(key):
        return ParameterInfo(
            name=key,
            type="ma_type",
            default=_ma_type_name(default),
            description=help_text,
            choices=list(MA_TYPES),
        )
    return ParameterInfo(name=key, type=_kind(default), default=default, description=help_text)
