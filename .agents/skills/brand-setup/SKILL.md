---
name: brand-setup
description: >-
  Phase 4 automated setup workflow for onboarding a D2C brand URL and catalog dataset
  into the internal e-commerce admin backend and verifying RBAC-protected agent JSON feeds.
---

# Brand Setup & Agent-Ready JSON Onboarding Skill

Use this skill when onboarding a new D2C brand (e.g., Nike, Gymshark, or a Shopify catalog export) into the **Agentic E-Commerce Admin & Inventory Management System**.

## Guardrails

- Strictly adhere to [project-standards.md](../../rules/project-standards.md):
  - **No public storefront routes:** The brand URL is for catalog/metadata reference only; never create customer-facing shopping or unauthenticated catalog routes.
  - **Unified RBAC:** All endpoints and MCP tools must authenticate through `get_current_actor` and `require_roles` in `backend/app/main.py`.
  - **Secret hygiene:** Never write real API keys or JWT secrets into tracked files; store local values only in `.env` (gitignored).

---

## Step 1: Configure & Seed the Base E-Commerce Admin Backend

1. **Validate Environment Configuration**
   - Confirm `.env` exists (derived from `.env.example`) with `DATABASE_URL`, `JWT_SECRET`, `GEMINI_API_KEY`, `BACKEND_URL`, and `AGENT_API_KEY`.
2. **Prepare Brand Catalog & Sales Data**
   - Map the input brand catalog (CSV/XLSX dataset or Shopify Admin product/variant export) into the schema required by `backend/seed.py`:
     - `Product`: `sku`, `name`, `category`, `unit_price`, `cost_price`, `reorder_threshold`
     - `Inventory`: `quantity_on_hand`, `reserved_quantity`, `warehouse_location`
     - `Sale`: `order_id`, `sku`, `channel` (`D2C Web`, `Mobile App`, `Marketplace`), `quantity_sold`, `unit_price`, `total_revenue`, `sold_at`
   - Either update the product/sales seed tables in `backend/seed.py` or bulk-import via `POST /api/excel/upload`.
3. **Run Database Seeding & Export Sample Data**
   - Execute:
     ```bash
     ./venv/bin/python backend/seed.py
     ```
   - Verify `sample-data/inventory_seed.xlsx` and `sample-data/sales_seed.csv` are regenerated cleanly.

---

## Step 2: Expose & Verify the Agent-Ready JSON Layer with RBAC

1. **Verify Backend Endpoints**
   - Start FastAPI (`./venv/bin/uvicorn backend.app.main:app --port 8000`) and confirm `GET /health` returns `200 OK`.
   - Confirm the three agent-ready JSON feeds respond accurately:
     - `GET /api/agent/catalog`
     - `GET /api/agent/inventory`
     - `GET /api/agent/sales`
2. **Verify Agent Keys & Token Exchange**
   - Confirm `Ops-Agent-Full` (`inventory_manager`) and `Auditor-Agent-ReadOnly` (`analyst`) keys are stored as SHA-256 hashes in the `agents` table.
   - Verify both `X-Agent-API-Key` header auth and `POST /api/agent/login` JWT issuance work for both agents.
3. **Verify RBAC Enforcement Matrix**
   - Unauthenticated `GET /api/agent/catalog` -> `401 Unauthorized`.
   - `Auditor-Agent-ReadOnly` (`analyst`) `GET /api/agent/*` -> `200 OK`.
   - `Auditor-Agent-ReadOnly` (`analyst`) `PATCH /api/inventory/{sku}` -> `403 Forbidden`.
   - `Ops-Agent-Full` (`inventory_manager`) `PATCH /api/inventory/{sku}` -> `200 OK`.
   - Non-`admin` `DELETE /api/products/{sku}` -> `403 Forbidden`; `admin` `DELETE /api/products/{sku}` -> `200 OK`.
4. **Verify MCP Server Integration**
   - Confirm `mcp-server/server.py` calls `BACKEND_URL` with `X-Agent-API-Key` and supports both `stdio` and `streamable-http` via `MCP_TRANSPORT`.
