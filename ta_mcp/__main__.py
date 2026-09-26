"""Entry point: `ta-mcp` runs the server over stdio."""

import logging
import os
import sys

from ta_mcp.server import create_server
from ta_mcp.settings import settings_from


def main() -> None:
    # stdout carries the stdio transport; everything else goes to stderr.
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    settings = settings_from(sys.argv[1:], os.environ)
    create_server(max_bars=settings.max_bars, max_steps=settings.max_steps).run(
        show_banner=False
    )


if __name__ == "__main__":
    main()
