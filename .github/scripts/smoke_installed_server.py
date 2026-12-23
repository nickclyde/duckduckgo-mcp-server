"""Smoke-test the installed console script the way an MCP client launches it.

The test suite talks to the server object in-process, so it cannot notice a broken
entry point, a missing runtime dependency, or a startup banner on stdout (which
corrupts the stdio transport). Run this in an environment that has only the built
wheel installed. It sends no searches or fetches.
"""

import asyncio
import subprocess
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

EXPECTED_TOOLS = {"search", "fetch_content", "expand_link"}


def check_stdout_is_clean(command: str) -> None:
    # With stdin at EOF the server starts, sees no client, and exits.
    result = subprocess.run([command], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    if result.returncode != 0:
        sys.exit(f"{command} exited with {result.returncode}:\n{result.stderr.decode(errors='replace')}")
    if result.stdout:
        sys.exit(f"{command} wrote non-protocol output to stdout: {result.stdout!r}")


async def list_tools(command: str) -> set[str]:
    async with Client(StdioServerParameters(command=command)) as client:
        return {tool.name for tool in (await client.list_tools()).tools}


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else "duckduckgo-mcp-server"
    check_stdout_is_clean(command)
    tools = asyncio.run(asyncio.wait_for(list_tools(command), timeout=30))
    missing = EXPECTED_TOOLS - tools
    if missing:
        sys.exit(f"Missing tools: {sorted(missing)} (got {sorted(tools)})")
    print(f"OK: {command} lists {sorted(tools)}")


if __name__ == "__main__":
    main()
