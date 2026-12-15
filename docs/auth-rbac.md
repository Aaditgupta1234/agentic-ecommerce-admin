# Authentication & Unified RBAC Specification

## Security Model

All UI routes (except `/login` and the `/` auth redirect) and all backend routes (except `GET /health`, `POST /api/auth/login`, and `POST /api/agent/login`) require authentication. Every caller—human or AI agent—is normalized into an `Actor` object by `get_current_actor` and gated by `require_roles(...)`.

```python
Actor(
    actor_id="user:1" | "agent:1",
    actor_type="human" | "agent",
    identifier="admin@demo.com" | "Ops-Agent-Full",
    role="admin" | "inventory_manager" | "analyst",
    display_name=...,
)
```

---

## Authentication Flows

### 1. Human JWT Flow (`POST /api/auth/login`)

1. Client posts credentials to `POST /api/auth/login` (`{"email": "...", "password": "..."}`).
2. Backend looks up `User` (`is_active == True`) and verifies the bcrypt hash via `passlib`.
3. Backend returns an `HS256` JWT signed with `JWT_SECRET` (12-hour expiration) plus the `actor` profile.
4. Frontend (`frontend/src/context/auth-context.tsx`) persists `{ token, email, fullName, role }` in React state and `localStorage` and sends `Authorization: Bearer <token>` on every API call.

### 2. Agent Authentication Flow (`X-Agent-API-Key` & `POST /api/agent/login`)

Agents authenticate in either of two ways:

- **Direct `X-Agent-API-Key` Header (scripts & MCP):**
  Send `X-Agent-API-Key: <plaintext_key>` on any protected endpoint. `get_current_actor` computes `SHA-256(key)` via `hash_api_key()` and matches `Agent.api_key_hash` where `Agent.is_active == True`.
- **Token Exchange (`POST /api/agent/login`):**
  Send `X-Agent-API-Key` header or JSON body `{"api_key": "<plaintext_key>"}` to `POST /api/agent/login`. The backend verifies the SHA-256 hash and issues an agent-scoped JWT (`actor_type: "agent"`), which can subsequently be sent as `Authorization: Bearer <token>`.

### 3. MCP Authentication Middleware (`mcp-server/server.py`)

- `mcp-server/server.py` reads `AGENT_API_KEY` and `BACKEND_URL` from the environment (configured in `.agents/mcp_config.json`, `mcp-server/mcp.json`, or `.env`).
- Every MCP tool sends `X-Agent-API-Key: <AGENT_API_KEY>` over `httpx` to the FastAPI backend.
- MCP tools never connect to SQLite/PostgreSQL directly; switching `AGENT_API_KEY` from `agent_live_admin_key_2026` (`inventory_manager`) to `agent_live_analyst_key_2026` (`analyst`) immediately blocks MCP stock mutations with `403 Forbidden` from the backend.

---

## Unified RBAC Permission Matrix

| Layer / Action | `admin` | `inventory_manager` | `analyst` |
| :--- | :---: | :---: | :---: |
| **UI: View Catalog, AI Workspace, Agent Tester** | Visible | Visible | Visible |
| **UI: Add Product Modal & Inline Edit Stock** | Enabled | Enabled | Hidden / Disabled |
| **UI: Upload Excel/CSV Button** | Enabled | Enabled | Hidden / Disabled |
| **UI: Download `.xlsx` / `.csv` Buttons** | Enabled | Enabled | Enabled |
| **UI: Delete Product Button** | **Visible / Enabled** | Hidden | Hidden |
| **REST: `GET /api/products`, `GET /api/products/{sku}`** | `200 OK` | `200 OK` | `200 OK` |
| **REST: `POST /api/products`** | `201 Created` | `201 Created` | `403 Forbidden` |
| **REST: `PATCH /api/inventory/{sku}` & `PATCH /api/agent/inventory/{sku}`** | `200 OK` | `200 OK` | `403 Forbidden` |
| **REST: `DELETE /api/products/{sku}`** | **`200 OK`** | `403 Forbidden` | `403 Forbidden` |
| **REST: `POST /api/excel/upload`** | `200 OK` | `200 OK` | `403 Forbidden` |
| **REST: `GET /api/excel/download`** | `200 OK` | `200 OK` | `200 OK` |
| **Prompt: `read`, `file_action`, `dashboard_spec`** | Allowed | Allowed | Allowed |
| **Prompt: `create` / `update` (`db_crud`)** | Allowed | Allowed | `403 Forbidden` |
| **Prompt: `delete` (`confirm_destructive: true`)** | **Allowed** | `403 Forbidden` | `403 Forbidden` |
| **Agent JSON Feeds: `GET /api/agent/catalog`, `/inventory`, `/sales`** | `200 OK` | `200 OK` | `200 OK` |
| **MCP: `list_products`, `get_sales_summary`, `get_agent_inventory_feed`** | Allowed | Allowed | Allowed |
| **MCP: `update_inventory_stock`** | Allowed | Allowed | `403 Forbidden` |

---

## Live Production Endpoints

- **Admin Dashboard (Vercel):** https://frontend-zeta-five-69.vercel.app
- **Backend API (Render):** https://agentic-ecommerce-admin.onrender.com
- **Swagger API Docs:** https://agentic-ecommerce-admin.onrender.com/docs
- **Health Endpoint:** https://agentic-ecommerce-admin.onrender.com/health
- **Remote MCP Server (Render):** https://agentic-ecommerce-mcp.onrender.com/mcp

---

## Seeded Demo Accounts & Agent Keys

| Actor Type | Identifier | Credential / Key | Role |
| :--- | :--- | :--- | :--- |
| Human | `admin@demo.com` | `Admin@123` | `admin` |
| Human | `manager@demo.com` | `Manager@123` | `inventory_manager` |
| Human | `analyst@demo.com` | `Analyst@123` | `analyst` |
| Agent | `Ops-Agent-Full` | `agent_live_admin_key_2026` | `inventory_manager` |
| Agent | `Auditor-Agent-ReadOnly` | `agent_live_analyst_key_2026` | `analyst` |
