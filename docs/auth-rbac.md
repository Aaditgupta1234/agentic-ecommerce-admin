# Authentication & Unified RBAC Design

## Guiding Principles

- **No Public Storefront or Anonymous Operational Endpoints:** Only `/health` and `/auth/login` are unauthenticated.
- **Single Source of Enforcement:** Human operators and AI agents / MCP tools pass through the same FastAPI RBAC dependency layer.

## Actors & Roles

| Role | Auth Mechanism | Capabilities |
| :--- | :--- | :--- |
| `admin` | Human JWT Bearer | Full inventory CRUD, bulk `.xlsx`/`.csv` import, user/role administration, audit log review, agent policy config |
| `manager` | Human JWT Bearer | Inventory updates, restock adjustments, sales exports, AI copilot queries |
| `viewer` | Human JWT Bearer | Read-only access to inventory tables, dashboards, and sales analytics |
| `agent` | `AGENT_API_KEY` (+ optional delegated user context) | Scoped read/analytics and guarded inventory mutations subject to backend policy limits and audit logging |

## Unified Middleware Flow

1. Extract credentials from either `Authorization: Bearer <jwt>` (human session) or `X-Agent-API-Key: <key>` (MCP / automated agent).
2. Resolve the caller into a normalized `ActorContext(actor_id, actor_type, role, permissions)`.
3. Enforce endpoint-level RBAC via FastAPI dependencies (e.g., `require_roles(["admin", "manager"])`).
4. Record every state-changing operation (human or agent) in an immutable audit trail with actor identity, role, timestamp, and payload summary.
