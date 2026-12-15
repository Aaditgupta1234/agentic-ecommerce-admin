"""FastMCP server exposing RBAC-authenticated inventory and sales tools via Backend API."""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastmcp import FastMCP


def _load_env_file() -> None:
    """Load repo-root .env variables when running the MCP server locally."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
AGENT_API_KEY = os.getenv("AGENT_API_KEY", "").strip()
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()

mcp = FastMCP("agentic-ecommerce-admin")


def _agent_headers() -> Dict[str, str]:
    """Build X-Agent-API-Key headers for unified backend RBAC enforcement."""
    if not AGENT_API_KEY:
        raise RuntimeError(
            "AGENT_API_KEY is not set. Configure AGENT_API_KEY in environment or .env."
        )
    return {"X-Agent-API-Key": AGENT_API_KEY}


async def _call_backend(
    method: str,
    path: str,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Execute a backend API request and return structured errors on HTTP failures."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.request(
                method=method,
                url=f"{BACKEND_URL}{path}",
                headers=_agent_headers(),
                params=params,
                json=json_body,
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        detail: Any
        try:
            detail = exc.response.json().get("detail", exc.response.text)
        except Exception:
            detail = exc.response.text
        return {
            "error": True,
            "status_code": exc.response.status_code,
            "detail": detail,
        }
    except httpx.RequestError as exc:
        return {
            "error": True,
            "status_code": 503,
            "detail": f"Backend request failed: {exc}",
        }


@mcp.tool()
async def list_products(
    category: Optional[str] = None,
    low_stock_only: bool = False,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """List products and current inventory stock from the backend API."""
    params: Dict[str, Any] = {}
    if category:
        params["category"] = category
    if low_stock_only:
        params["low_stock"] = "true"
    if search:
        params["search"] = search
    return await _call_backend("GET", "/api/products", params=params)


@mcp.tool()
async def update_inventory_stock(
    sku: str,
    quantity_on_hand: Optional[int] = None,
    new_stock_qty: Optional[int] = None,
    delta: Optional[int] = None,
    warehouse_location: Optional[str] = None,
    reorder_threshold: Optional[int] = None,
) -> Dict[str, Any]:
    """Update inventory stock level (absolute or delta) for a SKU via the backend API."""
    payload: Dict[str, Any] = {}
    target_qty = new_stock_qty if new_stock_qty is not None else quantity_on_hand
    if target_qty is not None:
        payload["quantity_on_hand"] = target_qty
    if delta is not None:
        payload["delta"] = delta
    if warehouse_location is not None:
        payload["warehouse_location"] = warehouse_location
    if reorder_threshold is not None:
        payload["reorder_threshold"] = reorder_threshold

    return await _call_backend(
        "PATCH",
        f"/api/agent/inventory/{sku.strip().upper()}",
        json_body=payload,
    )


@mcp.tool()
async def get_sales_summary(
    channel: Optional[str] = None,
    days: Optional[int] = None,
    limit: int = 25,
) -> Dict[str, Any]:
    """Fetch aggregated sales metrics and recent orders across D2C channels."""
    params: Dict[str, Any] = {"limit": limit}
    if channel:
        params["channel"] = channel
    if days is not None:
        params["days"] = days
    return await _call_backend("GET", "/api/agent/sales", params=params)


@mcp.tool()
async def get_agent_inventory_feed(low_stock_only: bool = False) -> Dict[str, Any]:
    """Fetch the agent-ready inventory feed including low-stock reorder recommendations."""
    return await _call_backend(
        "GET",
        "/api/agent/inventory",
        params={"low_stock_only": str(low_stock_only).lower()},
    )


if __name__ == "__main__":
    if MCP_TRANSPORT in ("http", "streamable-http"):
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("PORT", os.getenv("MCP_PORT", "8001")))
        mcp.run(transport=MCP_TRANSPORT, show_banner=False, host=host, port=port)
    else:
        mcp.run(transport="stdio", show_banner=False)
