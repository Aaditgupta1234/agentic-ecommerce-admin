# System Architecture

## Overview

The **Agentic E-Commerce Admin & Inventory Management System** is a strictly internal operations platform—no public storefront, shopping cart, or unauthenticated catalog routes exist. All human operators, AI prompt workflows, and MCP agents pass through a single FastAPI backend enforcing unified Role-Based Access Control (RBAC).

## Live Production Endpoints

- **Admin Dashboard (Vercel):** https://frontend-zeta-five-69.vercel.app
- **Backend API (Render):** https://agentic-ecommerce-admin.onrender.com
- **Swagger API Docs:** https://agentic-ecommerce-admin.onrender.com/docs
- **Health Endpoint:** https://agentic-ecommerce-admin.onrender.com/health
- **Remote MCP Server (Render):** https://agentic-ecommerce-mcp.onrender.com/mcp

## System Architecture Diagram

```mermaid
flowchart LR
    subgraph Clients["Authenticated Clients"]
        UI["Next.js Admin Panel (frontend/)"]
        MCP["FastMCP Server (mcp-server/ - stdio & streamable-http)"]
        EXT["External Agent / Evaluator (curl / HTTPX)"]
    end

    subgraph Backend["FastAPI Backend (backend/app/main.py)"]
        AUTH["Unified Auth & RBAC Layer (get_current_actor + require_roles)"]
        CRUD["Inventory & Product CRUD (/api/products, /api/inventory)"]
        EXCEL["Excel/CSV Engine (/api/excel/upload & /api/excel/download)"]
        PROMPT["Gemini Prompt Engine (/api/prompt)"]
        FEEDS["Agent JSON Endpoints (/api/agent/*)"]
    end

    subgraph ExternalAI["AI Inference"]
        GEMINI["Google Gemini API (google-genai: gemini-4-hydrogen)"]
    end

    subgraph Storage["Persistence & Seed Data"]
        DB[("Database (SQLite / PostgreSQL via SQLAlchemy)")]
        SEED["Seed & Sample Exports (backend/seed.py -> sample-data/)"]
    end

    UI -->|"Authorization: Bearer JWT"| AUTH
    MCP -->|"X-Agent-API-Key"| AUTH
    EXT -->|"Bearer JWT or X-Agent-API-Key"| AUTH

    AUTH --> CRUD
    AUTH --> EXCEL
    AUTH --> PROMPT
    AUTH --> FEEDS

    PROMPT -->|"Structured JSON response_schema"| GEMINI
    GEMINI -->|"PromptPlan JSON"| PROMPT

    CRUD --> DB
    EXCEL --> DB
    PROMPT --> DB
    FEEDS --> DB
    SEED --> DB
```

---

## Component Responsibilities

1. **Next.js Admin Panel (`frontend/`)**
   - Next.js 15 App Router + TypeScript + Tailwind CSS + TanStack Table + Recharts + `xlsx`.
   - Routes: `/login` (sign-in + evaluator quick-login), `/` (auth redirect), `/inventory`, `/ai-workspace`, and `/agent-access`.
   - Communicates with FastAPI via `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) with JWT Bearer tokens from `POST /api/auth/login`.

2. **FastAPI Backend & Unified RBAC (`backend/app/main.py`)**
   - Enforces authentication and role checks (`admin`, `inventory_manager`, `analyst`) uniformly across human sessions and AI agents.
   - Manages `User`, `Agent`, `Product`, `Inventory`, and `Sale` SQLAlchemy models defined in `backend/seed.py`.
   - Processes bulk `.xlsx` / `.csv` upserts (`pandas` + `openpyxl`) and streams formatted spreadsheet exports.

3. **Gemini API Prompt Engine (`POST /api/prompt`)**
   - Uses `google-genai` (`gemini-4-hydrogen`) with strict JSON `response_schema` (`PromptPlan`) so natural-language prompts resolve deterministically into `db_crud`, `file_action`, or `dashboard_spec`.

4. **Agent JSON Endpoints (`/api/agent/*`)**
   - `GET /api/agent/catalog`: Product catalog with unit/cost pricing, margin percentages, and reorder thresholds.
   - `GET /api/agent/inventory`: Live stock levels, `low_stock` flags, warehouse locations, and `recommended_reorder_qty`.
   - `GET /api/agent/sales`: Channel-aggregated revenue (`D2C Web`, `Mobile App`, `Marketplace`) and recent orders.

5. **FastMCP Server (`mcp-server/server.py`)**
   - Exposes `list_products`, `update_inventory_stock`, `get_sales_summary`, and `get_agent_inventory_feed` over `stdio` or `streamable-http` (`MCP_TRANSPORT`).
   - Communicates exclusively with `BACKEND_URL` over `httpx` using `X-Agent-API-Key`; never touches the database directly.

---

## End-to-End Request Flows

### 1. Excel Upload & Download Flow (`/api/excel/*`)

- **Upload (`POST /api/excel/upload`):**
  1. An `admin` or `inventory_manager` uploads a `.xlsx` or `.csv` file from `/inventory` (using `multipart/form-data`).
  2. `require_roles("admin", "inventory_manager")` blocks `analyst` callers with `403 Forbidden`.
  3. FastAPI parses the uploaded bytes with `pandas.read_excel(..., engine="openpyxl")` or `pandas.read_csv`, validates required columns (`sku`, `name`, `category`, `unit_price`), and performs a transactional bulk upsert across `Product` and `Inventory`.
  4. Returns `{ created, updated, total_processed }`.
- **Download (`GET /api/excel/download?format=xlsx|csv`):**
  1. Any authenticated role (`admin`, `inventory_manager`, `analyst`) requests `format=xlsx` or `format=csv`.
  2. FastAPI serializes all `Product` + `Inventory` records into a `pandas.DataFrame` and streams either an OpenPyXL workbook or UTF-8 CSV via `StreamingResponse` with `Content-Disposition` attachment headers.

### 2. Prompt-to-CRUD Flow (`POST /api/prompt`)

1. Operator submits a natural-language instruction in `/ai-workspace` (e.g., *"Update stock of NKE-PEG41-BLK-10 to 85"* or *"Delete SKU NKE-KOBE8-WHT-10"*).
2. `get_current_actor` validates the caller's JWT and extracts `Actor(role, identifier, actor_type)`.
3. Backend sends the prompt and catalog SKU context to `gemini-4-hydrogen` with `response_mime_type="application/json"` and `response_schema=PromptPlan`.
4. `_execute_plan` enforces RBAC against `plan.crud_operation`:
   - `read`: Allowed for `admin`, `inventory_manager`, `analyst`.
   - `create` / `update`: Allowed for `admin`, `inventory_manager`; `analyst` receives `403 Forbidden`.
   - `delete`: Restricted strictly to `admin`. If `confirm_destructive` (or `confirm`) is `false`, the backend returns `status: "confirmation_required"` with `requires_confirmation: true` and `pending_action`. The UI displays a confirmation dialog and resubmits with `confirm_destructive: true` before SQLAlchemy executes the delete.

### 3. On-Demand Dashboard Flow (`dashboard_spec`)

1. Operator submits an analytics prompt (e.g., *"Show a pie chart of sales revenue by channel"* or *"Create a bar chart of stock quantity by category"*).
2. Gemini returns `action_type: "dashboard_spec"` with `chart_type` (`bar`, `line`, `pie`, or `area`), `metric` (`revenue_by_category`, `revenue_by_channel`, `stock_by_category`, `low_stock_items`, or `daily_revenue`), and `chart_title`.
3. `_build_dashboard_spec` queries live SQLAlchemy aggregates across `Product`, `Inventory`, and `Sale`, returning Recharts-ready `x_key`, `y_keys`, `labels`, `data`, `explanation`, and `summary`.
4. `/ai-workspace` renders the responsive Recharts chart card alongside an underlying data table.

### 4. MCP Tool Execution Flow (`mcp-server/server.py`)

1. An MCP client invokes a tool (e.g., `update_inventory_stock(sku="NKE-PEG41-BLK-10", delta=10)` or `get_agent_inventory_feed(low_stock_only=True)`).
2. The FastMCP server reads `BACKEND_URL` and `AGENT_API_KEY`, attaches `X-Agent-API-Key`, and calls the corresponding FastAPI endpoint over `httpx`.
3. FastAPI hashes `X-Agent-API-Key` with SHA-256, resolves the active `Agent` row (`Ops-Agent-Full` or `Auditor-Agent-ReadOnly`), and enforces the exact same RBAC rules as human requests (`200 OK` for allowed actions, `403 Forbidden` if a read-only agent attempts a mutation).
