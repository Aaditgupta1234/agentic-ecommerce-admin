"""FastMCP server exposing RBAC-authenticated inventory and analytics tools."""

import os
import httpx
from fastmcp import FastMCP

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
AGENT_API_KEY = os.getenv("AGENT_API_KEY", "")

mcp = FastMCP("agentic-ecommerce-admin")


def _agent_headers(actor_role: str = "agent") -> dict[str, str]:
    """Build headers for unified RBAC verification on the FastAPI backend."""
    headers = {"X-Actor-Role": actor_role}
    if AGENT_API_KEY:
        headers["X-Agent-API-Key"] = AGENT_API_KEY
    return headers


@mcp.tool()
async def backend_health_check() -> dict:
    """Verify connectivity to the Admin & Inventory FastAPI backend."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"{BACKEND_URL}/health",
            headers=_agent_headers(),
        )
        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    mcp.run()
