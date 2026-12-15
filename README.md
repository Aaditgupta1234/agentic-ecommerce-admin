# Agentic E-Commerce Admin & Inventory Management System

## Project Overview

An internal-only **Agentic E-Commerce Admin & Inventory Management System** built for a D2C Nike catalog (25 SKUs, warehouse inventory tracking, and 100 multi-channel historical sales records). It combines an authenticated Next.js admin portal, a FastAPI backend with unified RBAC across human and AI callers, Gemini-powered natural-language operations (`Prompt-to-CRUD`, Excel/CSV exports, and on-demand Recharts dashboards), structured `/api/agent/*` JSON feeds, and a FastMCP server.

> **Security & Scope:** Strictly an internal admin & operations platform. There are **no** public storefront pages, customer shopping carts, or unauthenticated catalog endpoints.

### Architecture & Documentation

- [System Architecture & Data Flows](docs/architecture.md)
- [Authentication & Unified RBAC Matrix](docs/auth-rbac.md)
- [Phase 4 Automated Brand Setup Prompt](docs/setup-prompt.md)
- [Brand Setup Skill](.agents/skills/brand-setup/SKILL.md)

---

## Tech Stack

- **Frontend (`frontend/`):** Next.js 15 (App Router), TypeScript, Tailwind CSS, TanStack Table (`@tanstack/react-table`), Recharts, `xlsx` (SheetJS), Lucide Icons
- **Backend (`backend/`):** Python, FastAPI, Uvicorn, SQLAlchemy, SQLite / PostgreSQL (`psycopg2-binary`), Pandas, OpenPyXL, Passlib (`bcrypt`), PyJWT, Google GenAI SDK (`google-genai` using `gemini-4-hydrogen`), HTTPX
- **MCP Server (`mcp-server/`):** FastMCP (`fastmcp`), HTTPX (`stdio` & `streamable-http` transports)

---

## Live Deployed URLs

*(Update these placeholders after deploying to Vercel / Render)*

| Service | Platform | Live URL |
| :--- | :--- | :--- |
| **Admin Web App** | Vercel | `https://your-admin-web-app.vercel.app` |
| **Agentic JSON Base URL** | Render | `https://your-agentic-backend.onrender.com` |
| **Remote MCP Server URL** | Render / Worker | `https://your-remote-mcp-server.onrender.com/mcp` |

---

## Step-by-Step Local Setup

### 1. Environment Variables

Copy `.env.example` to `.env` at the repository root and set your values (`.env` is gitignored):

```bash
cp .env.example .env
```

Default local `.env` configuration:

```env
DATABASE_URL=sqlite:///./ecommerce_admin.db
JWT_SECRET=dev-secret-2026
GEMINI_API_KEY=your-gemini-api-key-here
BACKEND_URL=http://localhost:8000
AGENT_API_KEY=agent_live_admin_key_2026
```

> **Note:** `GEMINI_API_KEY` is required only for `POST /api/prompt`. All auth, RBAC, CRUD, Excel, and Agent JSON endpoints work immediately without a Gemini key.

### 2. Backend Setup (`backend/`)

*(Python 3.10+ recommended; e.g. `python3.13` so both Backend and FastMCP share one `venv`)*

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

# Initialize database (3 users, 2 agents, 25 Nike SKUs, 100 sales)
# and export sample-data/inventory_seed.xlsx + sample-data/sales_seed.csv
python backend/seed.py

# Start FastAPI backend on port 8000
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Frontend Setup (`frontend/`)

```bash
cd frontend
npm install

# Optional: override backend URL (defaults to http://localhost:8000)
# echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local

npm run dev
```

Open `http://localhost:3000` (unauthenticated visitors redirect to `/login`).

### 4. MCP Server Setup (`mcp-server/`)

Install `mcp-server/requirements.txt` into the Python 3.10+ `./venv`:

```bash
./venv/bin/pip install -r mcp-server/requirements.txt

# stdio transport (default, for IDE / desktop MCP clients)
MCP_TRANSPORT=stdio ./venv/bin/python mcp-server/server.py

# OR streamable-http transport (runs on port 8001 by default)
MCP_TRANSPORT=streamable-http MCP_PORT=8001 ./venv/bin/python mcp-server/server.py
```

Antigravity and evaluator client configurations are available in [.agents/mcp_config.json](.agents/mcp_config.json) and [mcp-server/mcp.json](mcp-server/mcp.json).

---

## Demo Test Credentials

### Human Accounts (`/login` & `POST /api/auth/login`)

| Role | Email | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@demo.com` | `Admin@123` | Full CRUD, Excel upload/download, AI workspace, **Delete SKU** |
| **Inventory Manager** | `manager@demo.com` | `Manager@123` | Create SKU, edit stock, Excel upload/download, AI workspace (Delete blocked `403`) |
| **Analyst (Read-Only)** | `analyst@demo.com` | `Analyst@123` | View catalog, Excel download, AI read/charts (`POST`/`PATCH`/`DELETE` blocked `403`) |

### AI Agent Keys (`X-Agent-API-Key` & `POST /api/agent/login`)

| Agent Name | API Key | Role | Permissions |
| :--- | :--- | :--- | :--- |
| `Ops-Agent-Full` | `agent_live_admin_key_2026` | `inventory_manager` | Read `/api/agent/*`, create SKUs, `PATCH /api/inventory/{sku}` (Delete blocked `403`) |
| `Auditor-Agent-ReadOnly` | `agent_live_analyst_key_2026` | `analyst` | Read `/api/products` and `/api/agent/*` (All mutations return `403 Forbidden`) |

---

## Sample Admin Prompts (`/ai-workspace` & `POST /api/prompt`)

- *"Show all low stock Running shoes"*
- *"Update stock of NKE-PEG41-BLK-10 to 85"*
- *"Create a bar chart of stock quantity by category"*
- *"Show a pie chart of sales revenue by channel"*
- *"Export current inventory as Excel"*
- *"Delete SKU NKE-KOBE8-WHT-10"* *(triggers confirmation modal; allowed for `admin` only)*

---

## Sample `curl` Commands for Evaluators

### 1. Human Login & List Inventory

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@demo.com","password":"Admin@123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/products | head -c 500
```

### 2. Agent Login & Agent-Ready JSON Feeds

```bash
# Exchange agent key for JWT (optional; X-Agent-API-Key also works directly)
curl -s -X POST http://localhost:8000/api/agent/login \
  -H "X-Agent-API-Key: agent_live_analyst_key_2026"

# Read-only Agent Catalog, Inventory & Sales Feeds
curl -s -H "X-Agent-API-Key: agent_live_analyst_key_2026" http://localhost:8000/api/agent/catalog
curl -s -H "X-Agent-API-Key: agent_live_analyst_key_2026" "http://localhost:8000/api/agent/inventory?low_stock_only=true"
curl -s -H "X-Agent-API-Key: agent_live_analyst_key_2026" http://localhost:8000/api/agent/sales
```

### 3. Verify Unified RBAC Enforcement (`200 OK` vs `403 Forbidden`)

```bash
# Read-only agent attempting stock mutation -> 403 Forbidden
curl -i -X PATCH http://localhost:8000/api/inventory/NKE-PEG41-BLK-10 \
  -H "X-Agent-API-Key: agent_live_analyst_key_2026" \
  -H "Content-Type: application/json" \
  -d '{"delta": 5}'

# Ops agent mutating stock -> 200 OK
curl -i -X PATCH http://localhost:8000/api/inventory/NKE-PEG41-BLK-10 \
  -H "X-Agent-API-Key: agent_live_admin_key_2026" \
  -H "Content-Type: application/json" \
  -d '{"delta": 5}'

# Ops agent attempting DELETE -> 403 Forbidden (admin only)
curl -i -X DELETE http://localhost:8000/api/products/NKE-PEG41-BLK-10 \
  -H "X-Agent-API-Key: agent_live_admin_key_2026"
```

### 4. Excel / CSV Download

```bash
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8000/api/excel/download?format=xlsx" \
  -o inventory_export.xlsx
```
