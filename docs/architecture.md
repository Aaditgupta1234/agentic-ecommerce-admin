# System Architecture

## Overview

The **Agentic E-Commerce Admin & Inventory Management System** is a strictly internal operations platform—no public storefront, shopping cart, or unauthenticated catalog routes exist. All human operators, AI prompt workflows, and MCP agents pass through a single FastAPI backend enforcing unified Role-Based Access Control (RBAC).

## System Architecture Diagram

```mermaid
flowchart LR
    subgraph Clients["Authenticated Clients"]
        UI["Human Admin UI (frontend/ - Next.js App Router)"]
        MCP["FastMCP Server (mcp-server/ - stdio & streamable-http)"]
        EXT["External Agent / Evaluator (curl / HTTPX)"]
    end

    subgraph Backend["FastAPI Backend (backend/app/main.py)"]
        AUTH["Unified Auth & RBAC Layer (get_current_actor + require_roles)"]
        CRUD["Inventory & Product CRUD (/api/products, /api/inventory)"]
        EXCEL["Excel/CSV Engine (/api/excel/upload & /api/excel/download)"]
        PROMPT["AI Prompt Orchestrator (/api/prompt)"]
        FEEDS["Agent-Ready JSON Feeds (/api/agent/*)"]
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

1. **Human Admin UI (`frontend/`)**
   - Next.js App Router + TypeScript + Tailwind CSS + TanStack Table + Recharts.
   - Routes: `/login` (public sign-in + evaluator quick-login), `/` (auth redirect), `/inventory`, `/ai-workspace`, and `/agent-access`.
   - Calls the FastAPI backend via `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) with JWT Bearer tokens stored from `/api/auth/login`.

2. **FastAPI Backend & Unified RBAC (`backend/app/main.py`)**
   - Enforces authentication and role checks (`admin`, `inventory_manager`, `analyst`) uniformly across human sessions and AI agents.
   - Manages `User`, `Agent`, `Product`, `Inventory`, and `Sale` SQLAlchemy models defined in `backend/seed.py`.
   - Processes bulk `.xlsx` / `.csv` upserts (`pandas` + `openpyxl`) and streams formatted spreadsheet exports.

3. **AI Prompt Layer (`POST /api/prompt`)**
   - Uses `google-genai` (`gemini-4-hydrogen`) with strict JSON `response_schema` (`PromptPlan`) so natural-language prompts resolve deterministically into `db_crud`, `file_action`, or `dashboard_spec`.

4. **Agent-Ready JSON Endpoints (`/api/agent/*`)**
   - `/api/agent/catalog`: Product catalog with unit/cost pricing, margin percentages, and reorder thresholds.
   - `/api/agent/inventory`: Live stock levels, `low_stock` flags, warehouse locations, and `recommended_reorder_qty`.
   - `/api/agent/sales`: Channel-aggregated revenue (`D2C Web`, `Mobile App`, `Marketplace`) and recent orders.

5. **FastMCP Server (`mcp-server/server.py`)**
   - Exposes `list_products`, `update_inventory_stock`, `get_sales_summary`, and `get_agent_inventory_feed` over `stdio` or `streamable-http` (`MCP_TRANSPORT`).
   - Communicates exclusively with `BACKEND_URL` over `httpx` using `X-Agent-API-Key`; never touches the database directly.

---

## End-to-End Data Flows

### 1. Prompt-to-CRUD Flow (`POST /api/prompt`)

1. Operator enters a natural-language instruction in `/ai-workspace` (e.g., *"Update stock of NKE-PEG41-BLK-10 to 85"* or *"Delete SKU NKE-KOBE8-WHT-10"*).
2. `get_current_actor` validates the caller's JWT and extracts `Actor(role, identifier, actor_type)`.
3. Backend sends the prompt and catalog SKU context to `gemini-4-hydrogen` with `response_mime_type="application/json"` and `response_schema=PromptPlan`.
4. `_execute_plan` enforces RBAC against `plan.crud_operation`:
   - `read`: Allowed for `admin`, `inventory_manager`, `analyst`.
   - `create` / `update`: Allowed for `admin`, `inventory_manager`; `analyst` receives `403 Forbidden`.
   - `delete`: Restricted strictly to `admin`. If `confirm_destructive` (or `confirm`) is `false`, the backend returns `status: "confirmation_required"` with `requires_confirmation: true` and `pending_action`. The UI displays a confirmation dialog and resubmits with `confirm_destructive: true` before SQLAlchemy executes the delete.

### 2. On-Demand Dashboard Generation Flow (`dashboard_spec`)

1. Operator submits an analytics prompt (e.g., *"Show a pie chart of sales revenue by channel"* or *"Create a bar chart of stock quantity by category"*).
2. Gemini returns `action_type: "dashboard_spec"` with `chart_type` (`bar`, `line`, `pie`, or `area`), `metric` (`revenue_by_category`, `revenue_by_channel`, `stock_by_category`, `low_stock_items`, or `daily_revenue`), and `chart_title`.
3. `_build_dashboard_spec` queries live SQLAlchemy aggregates across `Product`, `Inventory`, and `Sale`, returning Recharts-ready `x_key`, `y_keys`, `labels`, `data`, and `summary`.
4. `/ai-workspace` renders the responsive Recharts chart alongside an underlying data table.

### 3. MCP Tool Call Flow (`mcp-server/server.py`)

1. An MCP client invokes a tool (e.g., `update_inventory_stock(sku="NKE-PEG41-BLK-10", delta=10)` or `get_agent_inventory_feed(low_stock_only=True)`).
2. The FastMCP server reads `BACKEND_URL` and `AGENT_API_KEY`, attaches `X-Agent-API-Key`, and calls the corresponding FastAPI endpoint over `httpx`.
3. FastAPI hashes `X-Agent-API-Key` with SHA-256, looks up the active `Agent` row, resolves its role (`inventory_manager` or `analyst`), and enforces the exact same RBAC rules as human requests (`200 OK` for allowed actions, `403 Forbidden` if a read-only agent attempts a mutation).
