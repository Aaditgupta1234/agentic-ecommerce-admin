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

### 1. Human JWT Flow

1. Client posts credentials to `POST /api/auth/login` (`{"email": "...", "password": "..."}`).
2. Backend looks up `User` (`is_active == True`) and verifies the bcrypt hash via `passlib`.
3. Backend returns an `HS256` JWT signed with `JWT_SECRET` (12-hour expiration) plus the `actor` profile.
4. Frontend (`frontend/src/context/auth-context.tsx`) persists `{ token, email, fullName, role }` in React state and `localStorage` and sends `Authorization: Bearer <token>` on every API call.

### 2. Agent `X-Agent-API-Key` & `/api/agent/login` Flow

Agents authenticate in either of two ways:

- **Direct API Key Header (recommended for scripts & MCP):**
  Send `X-Agent-API-Key: <plaintext_key>` on any protected endpoint. `get_current_actor` computes `SHA-256(key)` via `hash_api_key()` and matches `Agent.api_key_hash` where `Agent.is_active == True`.
- **Token Exchange (`POST /api/agent/login`):**
  Send `X-Agent-API-Key` header or JSON body `{"api_key": "<plaintext_key>"}` to `POST /api/agent/login`. The backend verifies the SHA-256 hash and issues an agent-scoped JWT (`actor_type: "agent"`), which can subsequently be sent as `Authorization: Bearer <token>`.

### 3. MCP Server Authentication (`mcp-server/server.py`)

- `mcp-server/server.py` reads `AGENT_API_KEY` and `BACKEND_URL` from the environment (or `.env`).
- Every MCP tool sends `X-Agent-API-Key: <AGENT_API_KEY>` over `httpx` to the FastAPI backend.
- MCP tools never connect to SQLite/PostgreSQL directly; switching `AGENT_API_KEY` from `agent_live_admin_key_2026` (`inventory_manager`) to `agent_live_analyst_key_2026` (`analyst`) immediately restricts MCP mutations with `403 Forbidden` from the backend.

---

## Unified RBAC Permission Matrix

| Capability / Endpoint / Tool | `admin` | `inventory_manager` | `analyst` |
| :--- | :---: | :---: | :---: |
| **Auth & Identity** (`GET /api/auth/me`) | Allow | Allow | Allow |
| **REST: List Products** (`GET /api/products`) | Allow | Allow | Allow |
| **REST: Create Product** (`POST /api/products`) | Allow | Allow | `403 Forbidden` |
| **REST: Update Stock** (`PATCH /api/inventory/{sku}`) | Allow | Allow | `403 Forbidden` |
| **REST: Delete Product** (`DELETE /api/products/{sku}`) | **Allow** | `403 Forbidden` | `403 Forbidden` |
| **Excel/CSV Upload** (`POST /api/excel/upload`) | Allow | Allow | `403 Forbidden` |
| **Excel/CSV Download** (`GET /api/excel/download`) | Allow | Allow | Allow |
| **AI Prompt: Read / Query** (`POST /api/prompt` `read`) | Allow | Allow | Allow |
| **AI Prompt: Create / Update** (`POST /api/prompt` `create`/`update`) | Allow | Allow | `403 Forbidden` |
| **AI Prompt: Delete** (`POST /api/prompt` `delete` + `confirm_destructive: true`) | **Allow** | `403 Forbidden` | `403 Forbidden` |
| **AI Prompt: Dashboard & File Export** (`dashboard_spec`, `file_action`) | Allow | Allow | Allow |
| **Agent JSON Feeds** (`GET /api/agent/catalog`, `/inventory`, `/sales`) | Allow | Allow | Allow |
| **MCP: `list_products`, `get_sales_summary`, `get_agent_inventory_feed`** | Allow | Allow | Allow |
| **MCP: `update_inventory_stock`** | Allow | Allow | `403 Forbidden` |

---

## Seeded Demo Accounts & Agent Keys

| Actor Type | Identifier | Credential / Key | Role |
| :--- | :--- | :--- | :--- |
| Human | `admin@demo.com` | `Admin@123` | `admin` |
| Human | `manager@demo.com` | `Manager@123` | `inventory_manager` |
| Human | `analyst@demo.com` | `Analyst@123` | `analyst` |
| Agent | `Ops-Agent-Full` | `agent_live_admin_key_2026` | `inventory_manager` |
| Agent | `Auditor-Agent-ReadOnly` | `agent_live_analyst_key_2026` | `analyst` |
