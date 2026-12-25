"""Check a deployment with a fresh test user. Never place an order or print tokens."""
import asyncio
import os
import sys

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
                expected = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
                            "preview_order", "place_order", "track_order", "cancel_order"}
                if {tool.name for tool in tools.tools} != expected or not all(
                    tool.inputSchema and tool.outputSchema for tool in tools.tools
                ):
                    raise RuntimeError("MCP schemas")
                result = await session.call_tool("search_restaurants", {})
                if result.isError or not result.structuredContent:
                    raise RuntimeError("Search")
                dishes = [dish for restaurant in result.structuredContent["restaurants"]
                          for dish in restaurant["dishes"] if dish["price"] > 101]
                if not dishes:
                    raise RuntimeError("No suitable test dish")
                added = await session.call_tool("add_to_cart", {"dish_id": dishes[0]["id"], "quantity": 20})
                if added.isError:
                    raise RuntimeError("Cart")
                limited = await session.call_tool("preview_order", {"max_total": 300})
                preview = await session.call_tool("preview_order", {})
                if not limited.isError or preview.isError or not preview.structuredContent:
                    raise RuntimeError("Preview or budget")
                if not preview.structuredContent["requires_high_value_confirmation"]:
                    raise RuntimeError("High-value flag")
                refused = await session.call_tool("place_order", {
                    "confirmation_id": preview.structuredContent["confirmation_id"],
                    "high_value_confirmed": False,
                })
                if not refused.isError:
                    raise RuntimeError("High-value confirmation")
                for path in ("/api/groups", "/api/suggestions"):
                    check = await http.get(base + path)
                    check.raise_for_status()
                print("Health, token, eight MCP schemas, cart, budget, preview, high-value refusal, "
                      "groups and suggestions OK. No order placed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print("Deployment check failed:", type(exc).__name__)
        sys.exit(1)
