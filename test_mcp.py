import asyncio
from fastmcp import Client
from src.mcp_server import mcp


async def call(client, name, args=None):
    result = await client.call_tool(name, args or {})
    text = result.content[0].text
    print(f"\n[{name}] {text[:400]}")


async def main():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        print("Outils exposés :", [t.name for t in tools])
        await call(client, "load_file", {"path": "data/test_ventes.csv"})
        await call(client, "diagnose_data")
        await call(client, "clean_data")
        await call(client, "run_query", {"question": "Montre le total de la quantité par région"})
        await call(client, "make_chart_from_last", {"title": "Quantité par région"})


asyncio.run(main())