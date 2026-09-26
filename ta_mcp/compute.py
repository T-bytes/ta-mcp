"""Running Steps of Indicators over the agent's Series."""

import math

import numpy as np
from fastmcp.exceptions import ToolError
from talib import abstract

from ta_mcp.catalogue import (
    default_series,
    describe_params,
    input_names,
    lookup,
    validate_params,
)
from ta_mcp.models import BatchResult, Step, StepResult, Timestamp

# A Series as the agent sent it, or an earlier Step's Output kept at full precision.
type SeriesValues = list[float | None] | np.ndarray


def compute(
    inputs: dict[str, list[float | None]],
    steps: list[Step],
    timestamps: list[Timestamp] | None,
    tail: int | None,
    precision: int | None,
    max_bars: int,
    max_steps: int,
) -> BatchResult:
    if len(steps) > max_steps:
        raise ToolError(
            f"{len(steps)} Steps exceeds the limit of {max_steps} per call;"
            " split them across calls."
        )
    ids = [step.id for step in steps]
    for step_id in dict.fromkeys(ids):
        # Keeps "<step id>.<output>", the names Chained Outputs are read by, unambiguous.
        if "." in step_id:
            raise ToolError(f"Step id {step_id!r} contains '.', which Step Outputs use.")
        if ids.count(step_id) > 1:
            raise ToolError(f"Step id {step_id!r} is used more than once; give each its own.")
    series: dict[str, SeriesValues] = dict(inputs)
    results = {}
    for step in steps:
        try:
            bars, columns, output_names, lookback = _run(step, series, max_bars)
        except ToolError as err:
            raise ToolError(f"Step {step.id!r}: {err}") from err
        if timestamps is not None and len(timestamps) != bars:
            raise ToolError(
                f"Got {len(timestamps)} timestamps for {bars} Bars; they must match."
            )
        for output, column in zip(output_names, columns):
            chained = f"{step.id}.{output}"
            if chained in series:
                raise ToolError(
                    f"Step {step.id!r}: its Output {chained!r} would replace the Series of"
                    " that name; rename the Step."
                )
            kept = column.astype(np.float64)
            kept[:lookback] = np.nan
            series[chained] = kept
        if not step.include:
            continue
        start = 0 if tail is None else max(bars - tail, 0)
        results[step.id] = StepResult(
            name=step.name,
            outputs={
                output: [
                    None if i < lookback or _is_nan(v) else _round(v, precision)
                    for i, v in enumerate(column.tolist()[start:], start)
                ]
                for output, column in zip(output_names, columns)
            },
            lookback=lookback,
        )
    if timestamps is not None and tail is not None:
        timestamps = timestamps[max(len(timestamps) - tail, 0) :]
    return BatchResult(results=results, timestamps=timestamps)


def _run(
    step: Step, series: dict[str, SeriesValues], max_bars: int
) -> tuple[int, list[np.ndarray], list[str], int]:
    """Check one Step against the available Series and run it. Returns the Bar count,
    the raw Output columns with their names, and the Lookback."""
    name, params, input_mapping = step.name, step.params, step.input_mapping
    lookup(name)
    reads = default_series(name)
    for key in input_mapping:
        if key not in reads:
            raise ToolError(
                f"{key!r} is not a Default Series of {name}. {name} reads {', '.join(reads)}."
            )
    sources = {s: input_mapping.get(s, s) for s in reads}
    missing = [src for src in sources.values() if src not in series]
    if missing:
        message = (
            f"Missing series {', '.join(map(repr, missing))}. {name} reads {', '.join(reads)}"
            " (substitute others with input_mapping)."
        )
        if any("." in src for src in missing):
            outputs = [repr(s) for s in series if "." in s]
            message += (
                " A Step reads only earlier Steps' Outputs, as '<id>.<output>'."
                f" Available: {', '.join(outputs) or 'none'}."
            )
        raise ToolError(message)
    lengths = {src: len(series[src]) for src in sources.values()}
    if len(set(lengths.values())) > 1:
        listed = ", ".join(f"{s}: {n}" for s, n in lengths.items())
        raise ToolError(f"Series read by {name} must be the same length ({listed}).")

    bars = next(iter(lengths.values()))
    # TODO(dataset-handles): long histories hit this cap however the Series are batched;
    # only data that reaches the server without the agent writing it out lifts it.
    # See docs/adr/0002-stateless-calculator-scope.md.
    if bars > max_bars:
        raise ToolError(
            f"{bars} Bars exceeds the limit of {max_bars} per call. Send fewer Bars;"
            " most Indicators need only a few times their timeperiod of history."
        )
    for src in dict.fromkeys(sources.values()):
        _reject_gaps(src, series[src])

    function = abstract.Function(name)  # type: ignore
    arrays = {s: np.asarray(series[src], dtype=np.float64) for s, src in sources.items()}
    function.set_input_names(input_names(name))
    function.set_parameters(validate_params(name, params))
    function.set_input_arrays(arrays)
    try:
        raw = function.outputs
    except Exception as err:
        # TA-Lib doesn't expose Parameter ranges; it rejects out-of-range values at run time.
        if "TA_BAD_PARAM" not in str(err):
            raise
        raise ToolError(
            f"A parameter is out of range for {name} ({params}). {describe_params(name)}"
        ) from err
    columns = raw if isinstance(raw, list) else [raw]
    # TA-Lib skips Leading Nulls itself, but fills the warm-up of integer Outputs
    # with 0, which reads as a real value; null the whole warm-up instead.
    leading = max(_leading_nulls(series[src]) for src in sources.values())
    first_value = next(
        (i for i in range(bars) if not all(_is_nan(c[i]) for c in columns)), bars
    )
    lookback = min(max(leading + function.lookback, first_value), bars)
    return bars, columns, function.output_names, lookback


def _round(value, precision: int | None):
    if precision is None or not isinstance(value, float):
        return value
    return round(value, precision)


def _leading_nulls(values: SeriesValues) -> int:
    return next((i for i, v in enumerate(values) if _is_finite(v)), len(values))


def _reject_gaps(series: str, values: SeriesValues) -> None:
    for i in range(_leading_nulls(values), len(values)):
        if not _is_finite(values[i]):
            raise ToolError(
                f"Gap in series {series!r} at index {i}: {values[i]!r}. Only leading nulls"
                " are allowed; fill or drop the missing Bars before computing."
            )


def _is_finite(value) -> bool:
    return value is not None and math.isfinite(value)


def _is_nan(value) -> bool:
    return isinstance(value, float) and math.isnan(value)
