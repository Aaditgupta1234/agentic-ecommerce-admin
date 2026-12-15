# Agentic E-Commerce Admin & Inventory Management System

## Project Overview

An internal **Agentic E-Commerce Admin & Inventory Management System** designed for operations teams, inventory managers, and AI assistants. It combines a modern admin dashboard, a FastAPI backend with unified Role-Based Access Control (RBAC), and a FastMCP server enabling Gemini-powered or external MCP agents to query stock, analyze sales trends, import/export spreadsheets, and execute guarded inventory operations.

> **Scope Note:** This is an internal operations & admin platform—there are no public storefront or customer checkout routes.

---

## Tech Stack

- **Frontend (`frontend/`):** Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, TanStack Table, Recharts, `xlsx` (SheetJS)
- **Backend (`backend/`):** Python, FastAPI, Uvicorn, SQLAlchemy, PostgreSQL (`psycopg2-binary`), Pandas, OpenPyXL, Passlib (`bcrypt`), PyJWT, Google GenAI SDK (`google-genai`), HTTPX
- **MCP Server (`mcp-server/`):** FastMCP (`fastmcp`), HTTPX
- **Database:** PostgreSQL (or SQLite for quick local prototyping)

---

## Live Links

- **Admin Dashboard (Frontend):** `https://your-frontend-deployment.example.com` *(placeholder)*
- **Backend API & OpenAPI Docs:** `https://your-backend-deployment.example.com/docs` *(placeholder)*
- **MCP Server Endpoint:** `https://your-mcp-deployment.example.com/mcp` *(placeholder)*

---

## Local Setup

### 1. Environment Variables

Copy the example environment file and fill in your credentials:

```bash
cp .env.example .env
```

Required variables in `.env`:
- `GEMINI_API_KEY`
- `DATABASE_URL`
- `JWT_SECRET`
- `BACKEND_URL`
- `AGENT_API_KEY`

### 2. Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload --port 8000
```

### 3. MCP Server Setup

```bash
cd mcp-server
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python server.py
```

### 4. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

---

## Demo Credentials

*(Configured by `backend/seed.py` during database initialization)*

| Role | Email | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@example.com` | `AdminPass123!` *(placeholder)* | Full CRUD, bulk imports, user/RBAC management, agent approvals |
| **Inventory Manager** | `manager@example.com` | `ManagerPass123!` *(placeholder)* | Inventory updates, restocks, sales exports |
| **Viewer / Analyst** | `viewer@example.com` | `ViewerPass123!` *(placeholder)* | Read-only dashboards, analytics, and reports |

---

## Sample Prompts (AI Assistant / MCP Tools)

- *"Show me all SKUs whose current stock is below their reorder threshold."*
- *"Summarize top 5 revenue-generating categories from the last 30 days of sales."*
- *"Restock SKU `ELEC-1042` by 50 units and log the reason as Q4 replenishment."*
- *"Generate a low-stock restock recommendation table and prepare an Excel export."*
