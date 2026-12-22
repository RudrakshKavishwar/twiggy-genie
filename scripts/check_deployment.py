"""Check a running deployment without printing its bearer token."""
import asyncio
import os

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    base = os.getenv("CHECK_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    async with httpx.AsyncClient(timeout=45) as http:
        health = await http.get(base + "/health")
        health.raise_for_status()
        response = await http.post(base + "/api/eval/token", json={
            "diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})
        response.raise_for_status()
        http.headers["Authorization"] = "Bearer " + response.json()["token"]
        async with streamable_http_client(base + "/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                print(f"Health and token OK. Authenticated MCP tools: {len(tools.tools)}")


if __name__ == "__main__":
    asyncio.run(main())
