# Setup & Agent Bootstrap Prompts

## Environment Checklist

Before implementing features or running services, ensure `.env` is created from `.env.example` (never commit `.env`):

- `GEMINI_API_KEY`: Google Gemini API key for `google-genai`
- `DATABASE_URL`: PostgreSQL connection string (e.g., `postgresql+psycopg2://postgres:postgres@localhost:5432/agentic_ecommerce_admin`)
- `JWT_SECRET`: Strong random secret for signing JWT access tokens
- `BACKEND_URL`: Base URL of the FastAPI server (default `http://localhost:8000`)
- `AGENT_API_KEY`: Shared secret authenticating `mcp-server/` requests to the backend

## Starter Implementation Prompts

Use these prompts in follow-up sessions to build out each layer:

1. **Backend Core & RBAC:**
   > "Implement SQLAlchemy models (`User`, `Product`, `InventoryMovement`, `SaleRecord`, `AuditLog`), unified JWT + `AGENT_API_KEY` RBAC middleware in `backend/app/`, and `backend/seed.py` loading `sample-data/inventory_seed.xlsx` and `sample-data/sales_seed.csv`."

2. **Admin Dashboard Frontend:**
   > "Build the authenticated Next.js App Router dashboard in `frontend/` using shadcn/ui, TanStack Table for SKU inventory management, Recharts for sales & stock analytics, and `xlsx` for spreadsheet import/export."

3. **MCP Tools & Gemini Copilot:**
   > "Add RBAC-protected inventory query, low-stock alert, and guarded restock tools in `mcp-server/server.py`, and wire the Gemini copilot endpoint in `backend/app/`."
