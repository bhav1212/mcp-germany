import argparse
import asyncio
import sys

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

from . import providers as p

mcp = FastMCP("Bundesdaten Desk")
for fn, desc in [
    (
        p.station_board,
        "Current DB OpenBoards station arrivals or departures. Requires your subscribed DB credentials and an offset-aware start time.",
    ),
    (p.holidays, "Public or school holidays by Bundesland. Inclusive ISO date range."),
    (
        p.observation,
        "Latest available DWD station measurement with timestamp and units.",
    ),
    (
        p.warnings,
        "DWD warning headlines for an explicit warning-region ID; not an emergency service.",
    ),
    (
        p.timetable,
        "Planned DB arrivals and departures for one station-hour. Requires DB credentials.",
    ),
    (
        p.statistics,
        "Read a bounded sample of one GENESIS table and year. Requires a Destatis read token.",
    ),
    (
        p.jobs_search,
        "Create an official BA search link for a human; does not retrieve or redistribute listings.",
    ),
    (
        p.connections,
        "Plan connections on an operator-configured local MOTIS v6 instance.",
    ),
]:
    mcp.tool(description=desc)(fn)


async def inspect(live=False):
    async with stdio_client(
        StdioServerParameters(command=sys.executable, args=["-m", "mcp_germany.server"])
    ) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print(
                "Connected over MCP stdio\nTools: " + ", ".join(t.name for t in tools)
            )
            args = (
                {"state": "BW", "start": "2025-01-01", "end": "2025-01-01"}
                if live
                else {"what": "Datenanalyse", "where": "Berlin"}
            )
            result = await session.call_tool(
                "holidays" if live else "jobs_search", args
            )
            if result.isError:
                raise RuntimeError(result.content[0].text)
            print(result.content[0].text)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", nargs="?", choices=["serve", "inspect"], default="serve"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call the public holiday API during inspection",
    )
    args = parser.parse_args()
    if args.mode == "inspect":
        asyncio.run(inspect(args.live))
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
