---
trigger: always_on
---

# Project Standards: Agentic E-Commerce Admin & Inventory Management System

All contributors and AI coding agents operating in this repository MUST strictly adhere to the following rules:

1. **No Public Storefront Routes**
   - This system is strictly an internal **Admin & Inventory Management System**.
   - Do NOT create public storefront pages, customer-facing shopping carts, public checkout flows, or unauthenticated catalog browsing endpoints.
   - Every UI route (except `/login`) and every API route (except `/health` and `/auth/login`) must require authentication.

2. **Unified RBAC Middleware Across Human, Agent, and MCP Layers**
   - Every protected backend endpoint must enforce Role-Based Access Control (RBAC) through a single unified auth/RBAC dependency layer (`admin`, `manager`, `viewer`, `agent`).
   - Human users (via JWT Bearer tokens) and AI agents / MCP tools (via `AGENT_API_KEY` + scoped actor identity or forwarded user JWT) must pass through the exact same permission checks, audit logging, and policy guardrails.
   - Never bypass RBAC or database validation in MCP tools—MCP tools must call the backend API rather than mutating the database directly.

3. **Secret Hygiene (Never Commit Real `.env` Secrets)**
   - Never commit `.env`, `.env.local`, API keys, JWT signing secrets, database credentials, or service tokens.
   - Always keep `.env.example` updated with placeholder values only.
   - Verify `.gitignore` covers `.env`, `.env.local`, and local database files before committing.
