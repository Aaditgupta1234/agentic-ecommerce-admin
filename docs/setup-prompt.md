# Automated Brand Setup Prompt & Workflow (Phase 4)

Use this reusable prompt and two-step workflow to onboard any D2C brand into the **Agentic E-Commerce Admin & Inventory Management System** and expose its RBAC-protected agent JSON layer.

---

## Reusable Setup Prompt

Copy and customize the inputs (`<BRAND_NAME>`, `<BRAND_URL>`, `<CATALOG_FILE_OR_SHOPIFY_SOURCE>`, `<DATABASE_URL>`) when running an AI coding agent:

```markdown
You are onboarding a D2C brand into this `agentic-ecommerce-admin` repository.

Inputs:
- Brand Name: <BRAND_NAME>
- Brand URL: <BRAND_URL> (used for internal SKU metadata/reference only; NEVER create public storefront routes)
- Catalog Dataset / Source: <CATALOG_FILE_OR_SHOPIFY_SOURCE> (e.g., `sample-data/inventory_seed.xlsx`, a `.csv` export, or a Shopify Admin API product export)
- Database URL: <DATABASE_URL> (default `sqlite:///./ecommerce_admin.db`)

Execute the following two steps in strict compliance with `.agents/rules/project-standards.md`:

Step 1 — Configure & Seed the Base E-Commerce Admin Backend:
1. Ensure `.env` exists (copied from `.env.example`, never committed) with `DATABASE_URL`, `JWT_SECRET`, `GEMINI_API_KEY`, `BACKEND_URL`, and `AGENT_API_KEY`.
2. Update or extend `backend/seed.py` (or ingest via `POST /api/excel/upload`) to load the target brand's SKU catalog, categories, unit/cost prices, reorder thresholds, initial warehouse inventory, and historical sales channels (`D2C Web`, `Mobile App`, `Marketplace`).
3. If syncing from Shopify Admin API, map Shopify variants/inventory items into the `Product`, `Inventory`, and `Sale` SQLAlchemy models without adding any unauthenticated storefront routes.
4. Run `python backend/seed.py` (or upload via `POST /api/excel/upload`) and confirm `sample-data/inventory_seed.xlsx` and `sample-data/sales_seed.csv` reflect the brand catalog.

Step 2 — Expose & Verify the Agent-Ready JSON Layer with RBAC Tokens:
1. Confirm the FastAPI backend (`backend/app/main.py`) exposes:
   - `GET /api/agent/catalog`
   - `GET /api/agent/inventory`
   - `GET /api/agent/sales`
2. Verify SHA-256 hashed agent keys exist in the `agents` table for both a read-write operational agent (`inventory_manager`) and a read-only auditor agent (`analyst`).
3. Run automated verification checks confirming:
   - Unauthenticated requests to `/api/agent/*` return `401 Unauthorized`.
   - Valid `X-Agent-API-Key` and `POST /api/agent/login` Bearer JWT requests return `200 OK` on `/api/agent/catalog`, `/api/agent/inventory`, and `/api/agent/sales`.
   - `PATCH /api/inventory/{sku}` succeeds (`200 OK`) for the `inventory_manager` agent and is blocked (`403 Forbidden`) for the `analyst` agent.
   - `DELETE /api/products/{sku}` is blocked (`403 Forbidden`) for non-`admin` actors.
4. Verify `mcp-server/server.py` connects to `BACKEND_URL` using `X-Agent-API-Key` without direct database access.
```

---

## Two-Step Verification Checklist

### Step 1 Verification (Seed & Catalog)

```bash
./venv/bin/python backend/seed.py
```

Expected artifacts:
- Database initialized (`ecommerce_admin.db` or configured PostgreSQL)
- `sample-data/inventory_seed.xlsx`
- `sample-data/sales_seed.csv`

### Step 2 Verification (Agent JSON Layer & RBAC)

```bash
# 1. Unauthenticated access must fail (401)
curl -i http://localhost:8000/api/agent/catalog

# 2. Read-only agent can read feeds (200)
curl -s -H "X-Agent-API-Key: agent_live_analyst_key_2026" \
  http://localhost:8000/api/agent/inventory

# 3. Read-only agent cannot mutate stock (403)
curl -i -X PATCH \
  -H "X-Agent-API-Key: agent_live_analyst_key_2026" \
  -H "Content-Type: application/json" \
  -d '{"delta": 5}' \
  http://localhost:8000/api/inventory/NKE-PEG41-BLK-10

# 4. Ops agent can mutate stock (200)
curl -i -X PATCH \
  -H "X-Agent-API-Key: agent_live_admin_key_2026" \
  -H "Content-Type: application/json" \
  -d '{"delta": 5}' \
  http://localhost:8000/api/inventory/NKE-PEG41-BLK-10
```
