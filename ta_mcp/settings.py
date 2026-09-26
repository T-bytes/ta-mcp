"""Server settings from the command line and environment."""

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

DEFAULT_MAX_BARS = 10_000
MAX_BARS_ENV = "TA_MCP_MAX_BARS"
DEFAULT_MAX_STEPS = 50
MAX_STEPS_ENV = "TA_MCP_MAX_STEPS"


@dataclass(frozen=True)
class Settings:
    max_bars: int
    max_steps: int


def settings_from(argv: Sequence[str], environ: Mapping[str, str]) -> Settings:
    """Settings from flags, then environment, then defaults. Exits on invalid values."""
    parser = argparse.ArgumentParser(prog="ta-mcp", description="TA-Lib MCP server (stdio).")
    parser.add_argument(
        "--max-bars",
        type=_positive_int,
        help=f"Bar Cap: most Bars accepted per call (env {MAX_BARS_ENV}, "
        f"default {DEFAULT_MAX_BARS}).",
    )
    parser.add_argument(
        "--max-steps",
        type=_positive_int,
        help=f"Step Cap: most Steps accepted per call (env {MAX_STEPS_ENV}, "
        f"default {DEFAULT_MAX_STEPS}).",
    )
    args = parser.parse_args(argv)

    def resolve(flag: int | None, env: str, default: int) -> int:
        if flag is not None:
            return flag
        if env in environ:
            try:
                return _positive_int(environ[env])
            except argparse.ArgumentTypeError as err:
                parser.error(f"{env}: {err}")
        return default

    return Settings(
        max_bars=resolve(args.max_bars, MAX_BARS_ENV, DEFAULT_MAX_BARS),
        max_steps=resolve(args.max_steps, MAX_STEPS_ENV, DEFAULT_MAX_STEPS),
    )


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {value!r}")
    return number
