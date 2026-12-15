# System Architecture

## Overview

The **Agentic E-Commerce Admin & Inventory Management System** is an internal-only operations platform composed of three decoupled services sharing a single RBAC-enforced backend API:

```
+-----------------------+        JWT Bearer         +------------------------+
|  Next.js Admin UI     | ------------------------> |                        |
|  (frontend/)          |                           |  FastAPI Backend       |
+-----------------------+                           |  (backend/)            |
                                                    |  - Unified RBAC Layer  |
+-----------------------+   AGENT_API_KEY / JWT     |  - Inventory & Sales   |
|  FastMCP Server       | ------------------------> |  - Gemini AI Copilot   |
|  (mcp-server/)        |                           |  - Audit Logging       |
+-----------------------+                           +-----------+------------+
                                                                |
                                                        SQLAlchemy ORM
                                                                |
                                                    +-----------v------------+
                                                    |  PostgreSQL Database   |
                                                    +------------------------+
```

## Components

1. **Frontend (`frontend/`)**
   - Next.js App Router + TypeScript + Tailwind CSS + shadcn/ui.
   - TanStack Table for high-density inventory, SKU, and audit log grids.
   - Recharts for revenue, stock velocity, and low-stock risk visualizations.
   - `xlsx` for client-side Excel preview and formatted report exports.
   - **No public storefront routes:** All operational views sit behind authenticated admin layouts.

2. **Backend (`backend/`)**
   - FastAPI + Uvicorn + SQLAlchemy + PostgreSQL (`psycopg2-binary`).
   - `pandas` + `openpyxl` for server-side `.xlsx` and `.csv` bulk ingestion and validation.
   - `google-genai` for embedded admin assistant workflows (inventory forecasting, natural-language querying, restock recommendations).
   - `passlib[bcrypt]` + `pyjwt` for password hashing and JWT issuance/verification.

3. **MCP Server (`mcp-server/`)**
   - FastMCP server exposing structured tools over HTTPX to the FastAPI backend.
   - Never accesses the database directly; every tool call flows through the backend's unified RBAC middleware.

4. **Sample Data (`sample-data/`)**
   - Staging directory for `inventory_seed.xlsx` and `sales_seed.csv`, ingested by `backend/seed.py`.
