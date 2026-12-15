# Agentic E-Commerce Admin & Inventory Management System

An internal-only **Agentic E-Commerce Admin & Inventory Management System** combining a Next.js App Router admin console, a FastAPI backend with unified RBAC for human and AI callers, Gemini-powered natural-language CRUD and Recharts dashboards, Excel/CSV bulk operations, `/api/agent/*` JSON feeds, and a FastMCP server backed by Neon Serverless PostgreSQL.

> **Internal Operations Only:** There are no public storefront pages, customer shopping carts, or unauthenticated catalog endpoints. Every UI route (except `/login`) and every API endpoint (except `GET /health`, `POST /api/auth/login`, and `POST /api/agent/login`) enforces authentication.

---

## Live Deployment

| Component | Platform / Service | Live URL / Details |
| :--- | :--- | :--- |
| **Admin Dashboard** | Next.js on Vercel | https://frontend-zeta-five-69.vercel.app |
| **Backend REST API** | FastAPI on Render | https://agentic-ecommerce-admin.onrender.com |
| **Interactive API Docs** | Swagger UI (OpenAPI) | https://agentic-ecommerce-admin.onrender.com/docs |
| **Health Endpoint** | FastAPI Liveness Check | https://agentic-ecommerce-admin.onrender.com/health |
| **Remote MCP Server** | FastMCP (`http` transport) on Render | https://agentic-ecommerce-mcp.onrender.com/mcp |
| **Database** | Neon Serverless PostgreSQL | SQLAlchemy (`psycopg2-binary`, `pool_pre_ping=True`) |
| **AI Engine** | Google Gemini API | `google-genai` (`gemini-4-hydrogen`, JSON `response_schema`) |

> **Cold-Start Note:** Render Free-tier web services spin down after 15 minutes of inactivity and take **~50 seconds** to cold-start on the first request.

---

## Architecture & Repository Structure

### System Architecture

```text
+-----------------------------------+       +----------------------------------------+
|  Next.js Admin UI (frontend/)     |       |  AI Agents / External MCP Clients      |
|  - /login, /inventory             |       |  (Claude Desktop, Cursor, Windsurf,    |
|  - /ai-workspace, /agent-access   |       |   custom HTTP/stdio agents)            |
+-----------------+-----------------+       +-------------------+--------------------+
                  |                                             |
                  | Authorization: Bearer <JWT>                 | Streamable HTTP / stdio
                  |                                             v
                  |                         +----------------------------------------+
                  |                         |  FastMCP Server (mcp-server/server.py) |
                  |                         |  - list_products                       |
                  |                         |  - update_inventory_stock              |
                  |                         |  - get_sales_summary                   |
                  |                         |  - get_agent_inventory_feed            |
                  |                         +-------------------+--------------------+
                  |                                             |
                  +----------------------+----------------------+  X-Agent-API-Key
                                         |
                                         v
+------------------------------------------------------------------------------------+
|  FastAPI Backend & Unified RBAC Layer (backend/app/main.py)                        |
|  - Auth & RBAC: get_current_actor + require_roles (admin, inventory_manager, analyst)|
|  - Catalog & Stock CRUD: /api/products, /api/inventory/{sku}                       |
|  - Excel/CSV I/O: /api/excel/upload, /api/excel/download                           |
|  - Gemini Prompt Engine: POST /api/prompt                                          |
|  - Agent JSON Feeds: /api/agent/catalog, /api/agent/inventory, /api/agent/sales    |
+------------------------+------------------------------------+----------------------+
                         |                                    |
                         | SQLAlchemy ORM                     | Structured JSON schema
                         v                                    v
+-----------------------------------+       +----------------------------------------+
|  Neon Serverless PostgreSQL       |       |  Google Gemini API                     |
|  - users, agents, products,       |       |  - google-genai (gemini-4-hydrogen)    |
|    inventory, sales               |       |  - PromptPlan -> db_crud / file_action |
+-----------------------------------+       |    / dashboard_spec / clarification    |
                                            +----------------------------------------+
```

### Directory Tree

```text
agentic-ecommerce-admin/
├── frontend/                              # Next.js 15 App Router Admin Console
│   ├── src/app/
│   │   ├── page.tsx                       # Auth redirect (/inventory or /login)
│   │   ├── login/page.tsx                 # Login form + Evaluator Quick Login cards
│   │   └── (admin)/
│   │       ├── layout.tsx                 # Sidebar shell & role-badge top navbar
│   │       ├── inventory/page.tsx         # TanStack Table, stock edits, Excel/CSV I/O
│   │       ├── ai-workspace/page.tsx      # Prompt-to-CRUD, confirmation modal, Recharts
│   │       └── agent-access/page.tsx      # /api/agent/* feed & RBAC 403 tester
│   ├── src/context/auth-context.tsx       # JWT session & role persistence
│   └── src/lib/api.ts                     # Typed fetch client & file download helper
├── backend/                               # FastAPI API & SQLAlchemy Seeding
│   ├── app/main.py                        # Unified RBAC, CRUD, Excel, Gemini, Agent feeds
│   ├── seed.py                            # Models, Shopify/Nike seeder, XLSX/CSV export
│   ├── tests/test_full_audit.py           # 7-suite pytest end-to-end & edge-case suite
│   └── requirements.txt
├── mcp-server/                            # FastMCP Tool Server
│   ├── server.py                          # stdio & http/streamable-http MCP server
│   ├── mcp.json                           # Local stdio MCP client template
│   └── requirements.txt
├── sample-data/                           # Generated inventory_seed.xlsx & sales_seed.csv
├── docs/                                  # Architecture, RBAC matrix, Phase 4 setup prompt
├── render.yaml                            # Render blueprint (Backend + Remote MCP)
└── .github/workflows/ci-cd.yml            # GitHub Actions CI/CD (Python, Next.js, hooks)
```

---

## Evaluator Quick Start & RBAC Roles

Open the live Admin Dashboard at **https://frontend-zeta-five-69.vercel.app** (`/login`). The login screen provides one-click **Evaluator Quick Login** cards for all three roles (`admin@demo.com`, `manager@demo.com`, `analyst@demo.com`), so you can switch roles and inspect UI/API permissions immediately without manual typing.

### RBAC Role Summary

1. **Admin (`admin` — `admin@demo.com`):** Full product and stock CRUD (including `DELETE /api/products/{sku}`), Excel/CSV bulk uploads and downloads, AI Workspace execution (including confirmed destructive deletes), `/api/agent/*` JSON feeds, and the Agent RBAC tester (`/agent-access`).
2. **Inventory Manager (`inventory_manager` — `manager@demo.com`):** Product creation (`POST /api/products`), stock updates (`PATCH /api/inventory/{sku}` and `PATCH /api/agent/inventory/{sku}`), Excel/CSV bulk uploads and downloads, and AI Workspace queries/updates/charts (`DELETE` returns `403 Forbidden`).
3. **Analyst (`analyst` — `analyst@demo.com`):** Read-only access to catalog tables, `/api/agent/*` JSON feeds, Excel/CSV downloads, and AI Workspace read queries/dashboards/exports (all `POST`/`PATCH`/`DELETE` mutations return `403 Forbidden`).

### RBAC Permission Matrix

| Capability / Endpoint | `admin` | `inventory_manager` | `analyst` |
| :--- | :---: | :---: | :---: |
| `GET /api/products`, `GET /api/products/{sku}` | `200 OK` | `200 OK` | `200 OK` |
| `POST /api/products` | `201 Created` | `201 Created` | `403 Forbidden` |
| `PATCH /api/inventory/{sku}` & `PATCH /api/agent/inventory/{sku}` | `200 OK` | `200 OK` | `403 Forbidden` |
| `DELETE /api/products/{sku}` | **`200 OK`** | `403 Forbidden` | `403 Forbidden` |
| `POST /api/excel/upload` | `200 OK` | `200 OK` | `403 Forbidden` |
| `GET /api/excel/download?format=xlsx\|csv` | `200 OK` | `200 OK` | `200 OK` |
| `POST /api/prompt` (`read`, `dashboard_spec`, `file_action`) | `200 OK` | `200 OK` | `200 OK` |
| `POST /api/prompt` (`create` / `update`) | `200 OK` | `200 OK` | `403 Forbidden` |
| `POST /api/prompt` (`delete` + `confirm_destructive: true`) | **`200 OK`** | `403 Forbidden` | `403 Forbidden` |
| `GET /api/agent/catalog`, `/inventory`, `/sales` | `200 OK` | `200 OK` | `200 OK` |

---

## Remote MCP Server Setup & Tool Reference

The FastMCP server in `mcp-server/server.py` never accesses the database directly; every tool forwards requests to `BACKEND_URL` with the `X-Agent-API-Key` header (`AGENT_API_KEY` env var) so all MCP calls obey the unified RBAC layer.

- **Remote HTTP Endpoint:** `https://agentic-ecommerce-mcp.onrender.com/mcp` (`MCP_TRANSPORT=http`)
- **Authentication:** `AGENT_API_KEY` configured on the MCP server (and/or `X-Agent-API-Key` header for direct backend/agent calls; `POST /api/agent/login` also exchanges `X-Agent-API-Key` for an agent Bearer JWT).

### Client Configuration (`mcpServers`)

Add this snippet to your MCP client configuration (Claude Desktop, Cursor, Windsurf, or Antigravity):

```json
{
  "mcpServers": {
    "agentic-ecommerce-admin": {
      "url": "https://agentic-ecommerce-mcp.onrender.com/mcp",
      "headers": {
        "X-Agent-API-Key": "<YOUR_AGENT_API_KEY>"
      }
    }
  }
}
```

For local `stdio` execution, use [mcp-server/mcp.json](mcp-server/mcp.json) with `./venv/bin/python mcp-server/server.py` and `MCP_TRANSPORT=stdio`.

### Exposed MCP Tools (`mcp-server/server.py`)

*(No separate `@mcp.resource` endpoints are registered; all agent operations are exposed via the 4 tools below.)*

| Tool Name | Inputs | Backend Route | Capability |
| :--- | :--- | :--- | :--- |
| `list_products` | `category?: str`, `low_stock_only?: bool = False`, `search?: str` | `GET /api/products` | Lists catalog SKUs with stock quantities and `low_stock` flags. |
| `update_inventory_stock` | `sku: str`, `quantity_on_hand?: int`, `new_stock_qty?: int`, `delta?: int`, `warehouse_location?: str`, `reorder_threshold?: int` | `PATCH /api/agent/inventory/{sku}` | Updates absolute stock, relative delta, bin, or threshold (`403` for `analyst` keys). |
| `get_sales_summary` | `channel?: str`, `days?: int`, `limit?: int = 25` | `GET /api/agent/sales` | Returns `revenue_by_channel` aggregates and recent sales orders. |
| `get_agent_inventory_feed` | `low_stock_only?: bool = False` | `GET /api/agent/inventory` | Returns `stock_qty`, `needs_restock`, and `recommended_reorder_qty`. |

---

## Local Development & Environment Variables

### 1. Environment Variables

Copy `.env.example` to `.env` at the repository root (and `frontend/.env.example` to `frontend/.env.local` if overriding the frontend API URL). Never commit `.env` or `.env.local`.

| Variable | Service(s) | Placeholder / Example Value | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | `backend` | `sqlite:///./ecommerce_admin.db` (or `postgresql://...`) | SQLAlchemy database URI (`postgres://`/`postgresql://` auto-uses `psycopg2` + `pool_pre_ping`). |
| `JWT_SECRET` | `backend` | `<YOUR_32_CHAR_RANDOM_JWT_SECRET>` | HMAC-SHA256 secret for signing human and agent JWTs. |
| `GEMINI_API_KEY` | `backend` | `<YOUR_GOOGLE_GEMINI_API_KEY>` | Google Gemini API key used by `POST /api/prompt`. |
| `AGENT_API_KEY` | `backend`, `mcp-server` | `<YOUR_AGENT_API_KEY>` | Agent API key sent via `X-Agent-API-Key` header. |
| `FRONTEND_URL` | `backend` | `http://localhost:3000` | Primary frontend origin allowed by FastAPI CORS. |
| `CORS_ORIGINS` | `backend` | `http://localhost:3000,https://<your-app>.vercel.app` | Comma-separated CORS origins (`*.vercel.app` is also allowed by regex). |
| `MCP_TRANSPORT` | `mcp-server` | `stdio` (local) or `http` (Render) | Transport mode for `mcp-server/server.py`. |
| `BACKEND_URL` | `mcp-server` | `http://localhost:8000` | Base URL of the FastAPI backend called by MCP tools. |
| `NEXT_PUBLIC_API_URL` | `frontend` | `http://localhost:8000` | Backend base URL consumed by the Next.js client. |

### 2. Run Locally

**Backend (`backend/` — Python 3.10+):**

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

# Seed 3 RBAC users, 2 agent keys, 25 products, 100 sales + sample-data exports
python backend/seed.py

# Start FastAPI server on http://localhost:8000
uvicorn backend.app.main:app --reload --port 8000
```

**MCP Server (`mcp-server/`):**

```bash
pip install -r mcp-server/requirements.txt

# Run over stdio (default) or HTTP
MCP_TRANSPORT=stdio python mcp-server/server.py
# OR: MCP_TRANSPORT=http MCP_PORT=8001 python mcp-server/server.py
```

**Frontend (`frontend/`):**

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

### 3. Run Automated Audit Tests

```bash
./venv/bin/python -m pip install pytest
./venv/bin/python -m pytest backend/tests/test_full_audit.py -v
```

---

## Further Documentation

- [System Architecture & Data Flows](docs/architecture.md)
- [Authentication & Unified RBAC Specification](docs/auth-rbac.md)
- [Phase 4 Automated Brand Setup Workflow](docs/setup-prompt.md)
