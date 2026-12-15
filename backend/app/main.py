"""FastAPI entry point for the Agentic E-Commerce Admin & Inventory System."""

import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Agentic E-Commerce Admin & Inventory API",
    description=(
        "Internal operations and inventory management API. "
        "All operational endpoints require unified RBAC authentication."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:3000")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Liveness check for the admin backend."""
    return {"status": "ok", "service": "agentic-ecommerce-admin-backend"}
