import pytest
from fastmcp import Client

from ta_mcp.server import create_server


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    async with Client(create_server(max_bars=10_000)) as c:
        yield c
