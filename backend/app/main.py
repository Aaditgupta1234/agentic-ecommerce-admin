"""FastAPI backend with unified RBAC, inventory CRUD, Excel/CSV, Gemini AI, and Agent feeds."""

import io
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional

import jwt
import pandas as pd
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from google import genai
from google.genai import types
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from seed import (  # noqa: E402
    Agent,
    Base,
    Inventory,
    Product,
    Sale,
    SessionLocal,
    User,
    engine,
    hash_api_key,
    load_env_file,
    verify_password,
)

load_env_file()

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-2026")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 12
GEMINI_MODEL = "gemini-4-hydrogen"

ALL_ROLES = ("admin", "inventory_manager", "analyst")
WRITE_ROLES = ("admin", "inventory_manager")
ADMIN_ONLY = ("admin",)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Agentic E-Commerce Admin & Inventory API",
    description=(
        "Internal operations and inventory management API. "
        "All operational endpoints require unified RBAC authentication."
    ),
    version="1.0.0",
)

def _build_cors_config() -> Dict[str, Any]:
    """Build CORS origins/regex supporting local dev, FRONTEND_URL, CORS_ORIGINS, and Vercel previews."""
    raw_cors = os.getenv("CORS_ORIGINS", "").strip()
    if raw_cors == "*":
        return {"allow_origins": ["*"], "allow_origin_regex": None, "allow_credentials": False}

    origins = {
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }
    frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    if frontend_url:
        origins.add(frontend_url)
    if raw_cors:
        for item in raw_cors.split(","):
            cleaned = item.strip().rstrip("/")
            if cleaned:
                origins.add(cleaned)

    return {
        "allow_origins": sorted(origins),
        "allow_origin_regex": r"https://.*\.vercel\.app",
        "allow_credentials": True,
    }


_cors_cfg = _build_cors_config()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_cfg["allow_origins"],
    allow_origin_regex=_cors_cfg["allow_origin_regex"],
    allow_credentials=_cors_cfg["allow_credentials"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    """Yield a SQLAlchemy database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class Actor(BaseModel):
    actor_id: str
    actor_type: Literal["human", "agent"]
    identifier: str
    role: str
    display_name: str


class HumanLoginRequest(BaseModel):
    email: str
    password: str


class AgentLoginRequest(BaseModel):
    api_key: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    actor: Actor


class ProductCreateRequest(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    category: str = Field(..., min_length=2, max_length=128)
    unit_price: float = Field(..., gt=0)
    cost_price: float = Field(default=0.0, ge=0)
    reorder_threshold: int = Field(default=15, ge=0)
    quantity_on_hand: int = Field(default=0, ge=0)
    stock_qty: Optional[int] = Field(default=None, ge=0)
    reserved_quantity: int = Field(default=0, ge=0)
    warehouse_location: str = Field(default="WH-PDX-A1", max_length=128)

    @model_validator(mode="after")
    def _normalize_stock_alias(self) -> "ProductCreateRequest":
        if self.stock_qty is not None:
            self.quantity_on_hand = self.stock_qty
        return self


class InventoryPatchRequest(BaseModel):
    quantity_on_hand: Optional[int] = Field(default=None, ge=0)
    stock_qty: Optional[int] = Field(default=None, ge=0)
    delta: Optional[int] = None
    reserved_quantity: Optional[int] = Field(default=None, ge=0)
    warehouse_location: Optional[str] = Field(default=None, max_length=128)
    reorder_threshold: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _normalize_stock_alias(self) -> "InventoryPatchRequest":
        if self.stock_qty is not None and self.quantity_on_hand is None:
            self.quantity_on_hand = self.stock_qty
        return self


class PromptPlan(BaseModel):
    action_type: Literal["db_crud", "file_action", "dashboard_spec", "clarification"]
    summary: str = Field(..., description="Short human-readable summary of the planned action.")
    crud_operation: Optional[Literal["create", "read", "update", "delete"]] = Field(
        default=None, description="CRUD operation when action_type is db_crud."
    )
    sku: Optional[str] = Field(default=None, description="Target product SKU.")
    name: Optional[str] = Field(default=None, description="Product name for create/update.")
    category: Optional[str] = Field(default=None, description="Product category filter or value.")
    unit_price: Optional[float] = Field(default=None, description="Unit price in USD.")
    cost_price: Optional[float] = Field(default=None, description="Cost price in USD.")
    reorder_threshold: Optional[int] = Field(default=None, description="Low-stock reorder threshold.")
    quantity_on_hand: Optional[int] = Field(default=None, description="Absolute stock level.")
    quantity_delta: Optional[int] = Field(default=None, description="Relative stock change (+/-).")
    warehouse_location: Optional[str] = Field(default=None, description="Warehouse bin location.")
    low_stock_only: Optional[bool] = Field(
        default=None, description="Filter read results to SKUs below reorder_threshold."
    )
    search_query: Optional[str] = Field(default=None, description="Keyword search for read.")
    file_format: Optional[Literal["xlsx", "csv"]] = Field(
        default=None, description="Export format when action_type is file_action."
    )
    chart_type: Optional[Literal["bar", "line", "pie", "area"]] = Field(
        default=None, description="Recharts visualization type when action_type is dashboard_spec."
    )
    chart_title: Optional[str] = Field(default=None, description="Chart title.")
    metric: Optional[
        Literal[
            "revenue_by_category",
            "revenue_by_channel",
            "stock_by_category",
            "low_stock_items",
            "daily_revenue",
        ]
    ] = Field(default=None, description="Aggregated metric to compute for dashboard_spec.")
    limit: Optional[int] = Field(default=10, description="Max items for chart/query results.")


class PromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    confirm: bool = False
    confirm_destructive: bool = False
    pending_action: Optional[Dict[str, Any]] = None


def create_access_token(actor: Actor) -> str:
    """Create a signed JWT for either a human user or an authenticated agent."""
    expire = datetime.utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": actor.actor_id,
        "actor_type": actor.actor_type,
        "identifier": actor.identifier,
        "role": actor.role,
        "display_name": actor.display_name,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_actor(
    authorization: Optional[str] = Header(default=None),
    x_agent_api_key: Optional[str] = Header(default=None, alias="X-Agent-API-Key"),
    db: Session = Depends(get_db),
) -> Actor:
    """Unified auth dependency resolving both Human Bearer JWTs and Agent API Keys."""
    if x_agent_api_key:
        key_hash = hash_api_key(x_agent_api_key.strip())
        agent = (
            db.query(Agent)
            .filter(Agent.api_key_hash == key_hash, Agent.is_active.is_(True))
            .first()
        )
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or inactive agent API key",
            )
        return Actor(
            actor_id=f"agent:{agent.id}",
            actor_type="agent",
            identifier=agent.name,
            role=agent.role,
            display_name=agent.name,
        )

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired token: {exc}",
            ) from exc

        actor_type = payload.get("actor_type", "human")
        identifier = payload.get("identifier")
        if actor_type == "agent":
            agent = (
                db.query(Agent)
                .filter(Agent.name == identifier, Agent.is_active.is_(True))
                .first()
            )
            if not agent:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Agent account is inactive or missing",
                )
            return Actor(
                actor_id=f"agent:{agent.id}",
                actor_type="agent",
                identifier=agent.name,
                role=agent.role,
                display_name=agent.name,
            )

        user = (
            db.query(User)
            .filter(User.email == identifier, User.is_active.is_(True))
            .first()
        )
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or missing",
            )
        return Actor(
            actor_id=f"user:{user.id}",
            actor_type="human",
            identifier=user.email,
            role=user.role,
            display_name=user.full_name,
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required (Bearer JWT or X-Agent-API-Key)",
    )


def require_roles(*allowed_roles: str) -> Callable[[Actor], Actor]:
    """Enforce unified RBAC across human and agent callers."""

    def _role_checker(actor: Actor = Depends(get_current_actor)) -> Actor:
        if actor.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Role '{actor.role}' ({actor.actor_type}) is not permitted. "
                    f"Required role(s): {', '.join(allowed_roles)}"
                ),
            )
        return actor

    return _role_checker


def _serialize_product(product: Product, inv: Optional[Inventory]) -> Dict[str, Any]:
    qty = inv.quantity_on_hand if inv else 0
    reserved = inv.reserved_quantity if inv else 0
    available = max(qty - reserved, 0)
    return {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "category": product.category,
        "unit_price": product.unit_price,
        "cost_price": product.cost_price,
        "reorder_threshold": product.reorder_threshold,
        "is_active": product.is_active,
        "quantity_on_hand": qty,
        "reserved_quantity": reserved,
        "available_quantity": available,
        "warehouse_location": inv.warehouse_location if inv else "UNASSIGNED",
        "low_stock": qty <= product.reorder_threshold,
        "last_restocked_at": (
            inv.last_restocked_at.isoformat() if inv and inv.last_restocked_at else None
        ),
        "updated_at": product.updated_at.isoformat() if product.updated_at else None,
    }


def _query_products(
    db: Session,
    category: Optional[str] = None,
    low_stock: Optional[bool] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = db.query(Product, Inventory).outerjoin(
        Inventory, Product.id == Inventory.product_id
    )
    if category:
        query = query.filter(func.lower(Product.category) == category.strip().lower())
    if search:
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            func.lower(Product.name).like(term)
            | func.lower(Product.sku).like(term)
            | func.lower(Product.category).like(term)
        )
    rows = query.order_by(Product.id.asc()).all()
    items = [_serialize_product(p, inv) for p, inv in rows]
    if low_stock is True:
        items = [item for item in items if item["low_stock"]]
    elif low_stock is False:
        items = [item for item in items if not item["low_stock"]]
    return items


@app.get("/health", tags=["system"])
def health_check() -> Dict[str, str]:
    """Liveness check for the admin backend."""
    return {"status": "ok", "service": "agentic-ecommerce-admin-backend"}


@app.post("/api/auth/login", response_model=TokenResponse, tags=["auth"])
def human_login(payload: HumanLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate a human admin/manager/analyst user and issue a JWT."""
    user = (
        db.query(User)
        .filter(User.email == payload.email.strip().lower(), User.is_active.is_(True))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    actor = Actor(
        actor_id=f"user:{user.id}",
        actor_type="human",
        identifier=user.email,
        role=user.role,
        display_name=user.full_name,
    )
    return TokenResponse(access_token=create_access_token(actor), actor=actor)


@app.post("/api/agent/login", response_model=TokenResponse, tags=["auth"])
def agent_login(
    payload: Optional[AgentLoginRequest] = None,
    x_agent_api_key: Optional[str] = Header(default=None, alias="X-Agent-API-Key"),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an AI agent via X-Agent-API-Key header or request body."""
    raw_key = x_agent_api_key or (payload.api_key if payload else None)
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Agent API key is required",
        )
    key_hash = hash_api_key(raw_key.strip())
    agent = (
        db.query(Agent)
        .filter(Agent.api_key_hash == key_hash, Agent.is_active.is_(True))
        .first()
    )
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive agent API key",
        )
    actor = Actor(
        actor_id=f"agent:{agent.id}",
        actor_type="agent",
        identifier=agent.name,
        role=agent.role,
        display_name=agent.name,
    )
    return TokenResponse(access_token=create_access_token(actor), actor=actor)


@app.get("/api/auth/me", tags=["auth"])
def get_me(actor: Actor = Depends(get_current_actor)) -> Dict[str, Any]:
    """Return the authenticated human or agent actor profile."""
    return {"actor": actor.model_dump()}


@app.get("/api/products", tags=["inventory"])
def list_products(
    category: Optional[str] = Query(default=None),
    low_stock: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List products with inventory levels (accessible to all authenticated roles)."""
    items = _query_products(db, category=category, low_stock=low_stock, search=search)
    return {
        "actor": actor.model_dump(),
        "count": len(items),
        "items": items,
    }


@app.get("/api/products/{sku}", tags=["inventory"])
def get_product_by_sku(
    sku: str,
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Fetch a single product and its inventory record by SKU."""
    normalized_sku = sku.strip().upper()
    row = (
        db.query(Product, Inventory)
        .outerjoin(Inventory, Product.id == Inventory.product_id)
        .filter(Product.sku == normalized_sku)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SKU '{normalized_sku}' not found",
        )
    product, inv = row
    return {
        "actor": actor.model_dump(),
        "item": _serialize_product(product, inv),
    }


@app.post("/api/products", status_code=status.HTTP_201_CREATED, tags=["inventory"])
def create_product(
    payload: ProductCreateRequest,
    actor: Actor = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new product and its initial inventory record."""
    normalized_sku = payload.sku.strip().upper()
    existing = db.query(Product).filter(Product.sku == normalized_sku).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product with SKU '{normalized_sku}' already exists",
        )

    product = Product(
        sku=normalized_sku,
        name=payload.name.strip(),
        category=payload.category.strip(),
        unit_price=payload.unit_price,
        cost_price=payload.cost_price,
        reorder_threshold=payload.reorder_threshold,
        is_active=True,
    )
    db.add(product)
    db.flush()

    inv = Inventory(
        product_id=product.id,
        sku=normalized_sku,
        quantity_on_hand=payload.quantity_on_hand,
        reserved_quantity=payload.reserved_quantity,
        warehouse_location=payload.warehouse_location.strip(),
        last_restocked_at=datetime.utcnow(),
    )
    db.add(inv)
    db.commit()
    db.refresh(product)
    db.refresh(inv)
    return {
        "status": "created",
        "actor": actor.model_dump(),
        "item": _serialize_product(product, inv),
    }


def _apply_inventory_patch(
    sku: str,
    payload: InventoryPatchRequest,
    actor: Actor,
    db: Session,
) -> Dict[str, Any]:
    """Shared RBAC-protected inventory stock and threshold update handler."""
    normalized_sku = sku.strip().upper()
    product = db.query(Product).filter(Product.sku == normalized_sku).first()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SKU '{normalized_sku}' not found",
        )

    inv = db.query(Inventory).filter(Inventory.product_id == product.id).first()
    if not inv:
        inv = Inventory(product_id=product.id, sku=normalized_sku, quantity_on_hand=0)
        db.add(inv)
        db.flush()

    if payload.quantity_on_hand is not None and payload.delta is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'quantity_on_hand' or 'delta', not both",
        )

    if payload.quantity_on_hand is not None:
        inv.quantity_on_hand = payload.quantity_on_hand
        inv.last_restocked_at = datetime.utcnow()
    elif payload.delta is not None:
        new_qty = inv.quantity_on_hand + payload.delta
        if new_qty < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stock cannot go negative (current={inv.quantity_on_hand}, delta={payload.delta})",
            )
        inv.quantity_on_hand = new_qty
        if payload.delta > 0:
            inv.last_restocked_at = datetime.utcnow()

    if payload.reserved_quantity is not None:
        inv.reserved_quantity = payload.reserved_quantity
    if payload.warehouse_location is not None:
        inv.warehouse_location = payload.warehouse_location.strip()
    if payload.reorder_threshold is not None:
        product.reorder_threshold = payload.reorder_threshold

    db.commit()
    db.refresh(product)
    db.refresh(inv)
    return {
        "status": "updated",
        "actor": actor.model_dump(),
        "item": _serialize_product(product, inv),
    }


@app.patch("/api/inventory/{sku}", tags=["inventory"])
def update_inventory(
    sku: str,
    payload: InventoryPatchRequest,
    actor: Actor = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update inventory stock levels or threshold for a given SKU."""
    return _apply_inventory_patch(sku=sku, payload=payload, actor=actor, db=db)


@app.delete("/api/products/{sku}", tags=["inventory"])
def delete_product(
    sku: str,
    actor: Actor = Depends(require_roles(*ADMIN_ONLY)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Delete a product by SKU (strictly restricted to admin role)."""
    normalized_sku = sku.strip().upper()
    product = db.query(Product).filter(Product.sku == normalized_sku).first()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SKU '{normalized_sku}' not found",
        )

    db.delete(product)
    db.commit()
    return {
        "status": "deleted",
        "sku": normalized_sku,
        "actor": actor.model_dump(),
    }


@app.post("/api/excel/upload", tags=["excel"])
async def upload_excel_or_csv(
    file: UploadFile = File(...),
    actor: Actor = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Bulk upsert products and inventory from an uploaded .xlsx or .csv file."""
    filename = (file.filename or "").lower()
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        buffer = io.BytesIO(raw_bytes)
        if filename.endswith(".xlsx") or filename.endswith(".xls"):
            df = pd.read_excel(buffer, engine="openpyxl")
        elif filename.endswith(".csv"):
            df = pd.read_csv(buffer)
        else:
            raise HTTPException(
                status_code=400, detail="Unsupported file type. Upload .xlsx or .csv"
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}") from exc

    df.columns = [str(col).strip().lower() for col in df.columns]
    required_cols = {"sku", "name", "category", "unit_price"}
    missing = required_cols - set(df.columns)
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required column(s): {', '.join(sorted(missing))}",
        )

    created_count = 0
    updated_count = 0
    now = datetime.utcnow()

    for row_idx, row in df.iterrows():
        if pd.isna(row["sku"]):
            continue
        sku = str(row["sku"]).strip().upper()
        if not sku:
            continue

        excel_row_num = int(row_idx) + 2 if isinstance(row_idx, (int, float)) else 2
        if pd.isna(row["name"]) or pd.isna(row["category"]):
            raise HTTPException(
                status_code=400,
                detail=f"Row {excel_row_num}: 'name' and 'category' must not be empty.",
            )
        name = str(row["name"]).strip()
        category = str(row["category"]).strip()
        if not name or not category:
            raise HTTPException(
                status_code=400,
                detail=f"Row {excel_row_num}: 'name' and 'category' must not be blank.",
            )

        raw_qty = None
        if "quantity_on_hand" in df.columns and not pd.isna(row["quantity_on_hand"]):
            raw_qty = row["quantity_on_hand"]
        elif "stock_qty" in df.columns and not pd.isna(row["stock_qty"]):
            raw_qty = row["stock_qty"]

        try:
            unit_price = float(row["unit_price"])
            cost_price = (
                float(row["cost_price"])
                if "cost_price" in df.columns and not pd.isna(row["cost_price"])
                else round(unit_price * 0.45, 2)
            )
            reorder_threshold = (
                int(float(row["reorder_threshold"]))
                if "reorder_threshold" in df.columns and not pd.isna(row["reorder_threshold"])
                else 15
            )
            qty = int(float(raw_qty)) if raw_qty is not None else 0
            reserved = (
                int(float(row["reserved_quantity"]))
                if "reserved_quantity" in df.columns and not pd.isna(row["reserved_quantity"])
                else 0
            )
        except (ValueError, TypeError) as exc:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"Invalid numeric value at row {excel_row_num} (SKU '{sku}'): {exc}",
            ) from exc

        if unit_price <= 0 or cost_price < 0 or reorder_threshold < 0 or qty < 0 or reserved < 0:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Row {excel_row_num} (SKU '{sku}'): unit_price must be > 0 and "
                    "cost_price, reorder_threshold, quantity_on_hand, reserved_quantity must be >= 0."
                ),
            )

        warehouse = (
            str(row["warehouse_location"]).strip()
            if "warehouse_location" in df.columns
            and not pd.isna(row["warehouse_location"])
            else "WH-PDX-A1"
        )

        product = db.query(Product).filter(Product.sku == sku).first()
        if product is None:
            product = Product(
                sku=sku,
                name=name,
                category=category,
                unit_price=unit_price,
                cost_price=cost_price,
                reorder_threshold=reorder_threshold,
                is_active=True,
            )
            db.add(product)
            db.flush()
            inv = Inventory(
                product_id=product.id,
                sku=sku,
                quantity_on_hand=max(qty, 0),
                reserved_quantity=max(reserved, 0),
                warehouse_location=warehouse,
                last_restocked_at=now,
            )
            db.add(inv)
            created_count += 1
        else:
            product.name = name
            product.category = category
            product.unit_price = unit_price
            product.cost_price = cost_price
            product.reorder_threshold = reorder_threshold
            inv = db.query(Inventory).filter(Inventory.product_id == product.id).first()
            if inv is None:
                inv = Inventory(
                    product_id=product.id,
                    sku=sku,
                    quantity_on_hand=max(qty, 0),
                    reserved_quantity=max(reserved, 0),
                    warehouse_location=warehouse,
                    last_restocked_at=now,
                )
                db.add(inv)
            else:
                inv.quantity_on_hand = max(qty, 0)
                inv.reserved_quantity = max(reserved, 0)
                inv.warehouse_location = warehouse
                inv.last_restocked_at = now
            updated_count += 1

    db.commit()
    return {
        "status": "ok",
        "actor": actor.model_dump(),
        "created": created_count,
        "updated": updated_count,
        "total_processed": created_count + updated_count,
    }


@app.get("/api/excel/download", tags=["excel"])
def download_excel_or_csv(
    format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Download the full product & inventory snapshot as .xlsx or .csv."""
    items = _query_products(db)
    df = pd.DataFrame(items)

    if format == "csv":
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return StreamingResponse(
            io.BytesIO(csv_bytes),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="inventory_export.csv"',
                "X-Exported-By": actor.identifier,
            },
        )

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Inventory")
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="inventory_export.xlsx"',
            "X-Exported-By": actor.identifier,
        },
    )


def _build_dashboard_spec(plan: PromptPlan, db: Session) -> Dict[str, Any]:
    """Aggregate database metrics into a Recharts-compatible dashboard specification."""
    metric = plan.metric or "revenue_by_category"
    limit = max(1, min(plan.limit or 10, 50))
    chart_type = plan.chart_type or "bar"

    if metric == "revenue_by_channel":
        rows = (
            db.query(
                Sale.channel,
                func.sum(Sale.total_revenue).label("revenue"),
                func.sum(Sale.quantity_sold).label("units_sold"),
            )
            .group_by(Sale.channel)
            .order_by(func.sum(Sale.total_revenue).desc())
            .all()
        )
        data = [
            {
                "label": r.channel,
                "revenue": round(float(r.revenue or 0), 2),
                "units_sold": int(r.units_sold or 0),
            }
            for r in rows
        ]
        title = plan.chart_title or "Revenue by Sales Channel"
        x_key = "label"
        y_keys = ["revenue", "units_sold"]

    elif metric == "stock_by_category":
        rows = (
            db.query(
                Product.category,
                func.sum(Inventory.quantity_on_hand).label("total_stock"),
                func.count(Product.id).label("sku_count"),
            )
            .join(Inventory, Product.id == Inventory.product_id)
            .group_by(Product.category)
            .order_by(func.sum(Inventory.quantity_on_hand).desc())
            .all()
        )
        data = [
            {
                "label": r.category,
                "total_stock": int(r.total_stock or 0),
                "sku_count": int(r.sku_count or 0),
            }
            for r in rows
        ]
        title = plan.chart_title or "Inventory Stock by Category"
        x_key = "label"
        y_keys = ["total_stock", "sku_count"]

    elif metric == "low_stock_items":
        low_items = _query_products(db, low_stock=True)[:limit]
        data = [
            {
                "label": item["sku"],
                "name": item["name"],
                "quantity_on_hand": item["quantity_on_hand"],
                "reorder_threshold": item["reorder_threshold"],
            }
            for item in low_items
        ]
        title = plan.chart_title or "Low-Stock SKUs vs Reorder Threshold"
        x_key = "label"
        y_keys = ["quantity_on_hand", "reorder_threshold"]

    elif metric == "daily_revenue":
        sales = db.query(Sale).order_by(Sale.sold_at.asc()).all()
        by_day: Dict[str, Dict[str, Any]] = {}
        for s in sales:
            day = s.sold_at.strftime("%Y-%m-%d")
            bucket = by_day.setdefault(
                day, {"label": day, "revenue": 0.0, "units_sold": 0}
            )
            bucket["revenue"] = round(bucket["revenue"] + s.total_revenue, 2)
            bucket["units_sold"] += s.quantity_sold
        data = list(by_day.values())[-limit:]
        title = plan.chart_title or "Daily Revenue Trend"
        chart_type = plan.chart_type or "line"
        x_key = "label"
        y_keys = ["revenue", "units_sold"]

    else:  # revenue_by_category
        rows = (
            db.query(
                Product.category,
                func.sum(Sale.total_revenue).label("revenue"),
                func.sum(Sale.quantity_sold).label("units_sold"),
            )
            .join(Sale, Product.id == Sale.product_id)
            .group_by(Product.category)
            .order_by(func.sum(Sale.total_revenue).desc())
            .limit(limit)
            .all()
        )
        data = [
            {
                "label": r.category,
                "revenue": round(float(r.revenue or 0), 2),
                "units_sold": int(r.units_sold or 0),
            }
            for r in rows
        ]
        title = plan.chart_title or "Revenue by Product Category"
        x_key = "label"
        y_keys = ["revenue", "units_sold"]

    total_revenue = round(sum(float(d.get("revenue", 0)) for d in data), 2)
    return {
        "chart_type": chart_type,
        "title": title,
        "explanation": plan.summary,
        "metric": metric,
        "x_key": x_key,
        "y_key": y_keys[0] if y_keys else "value",
        "y_keys": y_keys,
        "labels": [d["label"] for d in data],
        "data": data,
        "summary": {
            "point_count": len(data),
            "total_revenue_in_view": total_revenue,
        },
    }


def _execute_plan(
    plan: PromptPlan,
    actor: Actor,
    db: Session,
    confirm: bool,
) -> Dict[str, Any]:
    """Enforce RBAC and execute a structured PromptPlan."""
    if plan.action_type == "clarification":
        return {
            "status": "clarification",
            "action_type": "clarification",
            "summary": plan.summary,
            "actor": actor.model_dump(),
            "items": [],
        }

    if plan.action_type == "file_action":
        fmt = plan.file_format or "xlsx"
        items = _query_products(db)
        return {
            "status": "ready",
            "action_type": "file_action",
            "summary": plan.summary,
            "actor": actor.model_dump(),
            "file_action": {
                "format": fmt,
                "filename": f"inventory_export.{fmt}",
                "download_url": f"/api/excel/download?format={fmt}",
                "row_count": len(items),
            },
        }

    if plan.action_type == "dashboard_spec":
        spec = _build_dashboard_spec(plan, db)
        return {
            "status": "ready",
            "action_type": "dashboard_spec",
            "summary": plan.summary,
            "actor": actor.model_dump(),
            "dashboard_spec": spec,
        }

    # db_crud
    op = plan.crud_operation or "read"

    if op == "read":
        items = _query_products(
            db,
            category=plan.category,
            low_stock=plan.low_stock_only,
            search=plan.search_query or plan.sku,
        )
        limit = max(1, min(plan.limit or 25, 100))
        return {
            "status": "executed",
            "action_type": "db_crud",
            "crud_operation": "read",
            "summary": plan.summary,
            "actor": actor.model_dump(),
            "count": len(items[:limit]),
            "items": items[:limit],
        }

    if op == "delete":
        if actor.role not in ADMIN_ONLY:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor.role}' cannot perform destructive delete actions (admin only).",
            )
        if not plan.sku:
            raise HTTPException(
                status_code=400, detail="A target 'sku' is required to delete a product."
            )
        target_sku = plan.sku.strip().upper()
        product = db.query(Product).filter(Product.sku == target_sku).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"SKU '{target_sku}' not found.")

        if not confirm:
            return {
                "status": "confirmation_required",
                "requires_confirmation": True,
                "action_type": "db_crud",
                "crud_operation": "delete",
                "summary": plan.summary,
                "confirmation_message": (
                    f"Destructive action: permanently delete '{product.name}' ({target_sku}) "
                    "and its inventory/sales history? Re-submit with confirm=true to proceed."
                ),
                "pending_action": plan.model_dump(),
                "actor": actor.model_dump(),
            }

        db.delete(product)
        db.commit()
        return {
            "status": "executed",
            "action_type": "db_crud",
            "crud_operation": "delete",
            "sku": target_sku,
            "summary": plan.summary,
            "actor": actor.model_dump(),
        }

    if actor.role not in WRITE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{actor.role}' is read-only and cannot execute '{op}' mutations.",
        )

    if op == "create":
        if not plan.sku or not plan.name or not plan.category or plan.unit_price is None:
            raise HTTPException(
                status_code=400,
                detail="Creating a product requires sku, name, category, and unit_price.",
            )
        target_sku = plan.sku.strip().upper()
        if db.query(Product).filter(Product.sku == target_sku).first():
            raise HTTPException(status_code=409, detail=f"SKU '{target_sku}' already exists.")
        product = Product(
            sku=target_sku,
            name=plan.name.strip(),
            category=plan.category.strip(),
            unit_price=float(plan.unit_price),
            cost_price=float(plan.cost_price if plan.cost_price is not None else round(plan.unit_price * 0.45, 2)),
            reorder_threshold=int(plan.reorder_threshold if plan.reorder_threshold is not None else 15),
            is_active=True,
        )
        db.add(product)
        db.flush()
        inv = Inventory(
            product_id=product.id,
            sku=target_sku,
            quantity_on_hand=max(int(plan.quantity_on_hand or 0), 0),
            reserved_quantity=0,
            warehouse_location=(plan.warehouse_location or "WH-PDX-A1").strip(),
            last_restocked_at=datetime.utcnow(),
        )
        db.add(inv)
        db.commit()
        db.refresh(product)
        db.refresh(inv)
        return {
            "status": "executed",
            "action_type": "db_crud",
            "crud_operation": "create",
            "summary": plan.summary,
            "actor": actor.model_dump(),
            "item": _serialize_product(product, inv),
        }

    # update
    if not plan.sku:
        raise HTTPException(status_code=400, detail="Target 'sku' is required for update.")
    target_sku = plan.sku.strip().upper()
    product = db.query(Product).filter(Product.sku == target_sku).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"SKU '{target_sku}' not found.")
    inv = db.query(Inventory).filter(Inventory.product_id == product.id).first()
    if not inv:
        inv = Inventory(product_id=product.id, sku=target_sku, quantity_on_hand=0)
        db.add(inv)
        db.flush()

    if plan.quantity_on_hand is not None:
        if plan.quantity_on_hand < 0:
            raise HTTPException(status_code=400, detail="quantity_on_hand cannot be negative.")
        inv.quantity_on_hand = plan.quantity_on_hand
        inv.last_restocked_at = datetime.utcnow()
    elif plan.quantity_delta is not None:
        new_qty = inv.quantity_on_hand + plan.quantity_delta
        if new_qty < 0:
            raise HTTPException(status_code=400, detail="Resulting stock cannot be negative.")
        inv.quantity_on_hand = new_qty
        if plan.quantity_delta > 0:
            inv.last_restocked_at = datetime.utcnow()

    if plan.unit_price is not None:
        product.unit_price = plan.unit_price
    if plan.reorder_threshold is not None:
        product.reorder_threshold = plan.reorder_threshold
    if plan.warehouse_location is not None:
        inv.warehouse_location = plan.warehouse_location.strip()

    db.commit()
    db.refresh(product)
    db.refresh(inv)
    return {
        "status": "executed",
        "action_type": "db_crud",
        "crud_operation": "update",
        "summary": plan.summary,
        "actor": actor.model_dump(),
        "item": _serialize_product(product, inv),
    }


@app.post("/api/prompt", tags=["ai"])
def handle_ai_prompt(
    payload: PromptRequest,
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Translate natural-language admin prompts via Gemini into RBAC-enforced actions."""
    is_confirmed = payload.confirm or payload.confirm_destructive
    if is_confirmed and payload.pending_action:
        plan = PromptPlan.model_validate(payload.pending_action)
        return _execute_plan(plan, actor=actor, db=db, confirm=True)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not configured in .env",
        )

    catalog_snapshot = _query_products(db)
    sku_hints = ", ".join(f"{item['sku']} ({item['name']})" for item in catalog_snapshot[:25])

    system_instruction = (
        "You are an internal e-commerce admin operations planner for a Nike D2C catalog. "
        "Convert the operator's prompt into a strict JSON action matching the schema. "
        "Choose action_type from: 'db_crud', 'file_action', or 'dashboard_spec'. "
        f"Known SKUs: {sku_hints}. "
        f"Current caller role is '{actor.role}'."
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=payload.prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=PromptPlan,
                temperature=0.1,
            ),
        )
        if getattr(response, "parsed", None) is not None:
            plan = PromptPlan.model_validate(response.parsed)
        elif response.text:
            plan = PromptPlan.model_validate_json(response.text)
        else:
            raise ValueError("Empty response from Gemini model")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini inference error: {exc}",
        ) from exc

    return _execute_plan(plan, actor=actor, db=db, confirm=is_confirmed)


@app.get("/api/agent/catalog", tags=["agent-feeds"])
def agent_catalog_feed(
    category: Optional[str] = Query(default=None),
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Agent-ready structured product catalog feed."""
    query = db.query(Product).filter(Product.is_active.is_(True))
    if category:
        query = query.filter(func.lower(Product.category) == category.strip().lower())
    products = query.order_by(Product.sku.asc()).all()
    return {
        "feed": "agent_catalog",
        "generated_at": datetime.utcnow().isoformat(),
        "actor": actor.model_dump(),
        "total_products": len(products),
        "products": [
            {
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "unit_price": p.unit_price,
                "cost_price": p.cost_price,
                "margin_pct": round(((p.unit_price - p.cost_price) / p.unit_price) * 100, 2)
                if p.unit_price > 0
                else 0.0,
                "reorder_threshold": p.reorder_threshold,
            }
            for p in products
        ],
    }


@app.get("/api/agent/inventory", tags=["agent-feeds"])
def agent_inventory_feed(
    low_stock_only: bool = Query(default=False),
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Agent-ready inventory snapshot with low-stock and reorder recommendations."""
    items = _query_products(db, low_stock=True if low_stock_only else None)
    enriched = []
    for item in items:
        deficit = max(item["reorder_threshold"] - item["quantity_on_hand"], 0)
        enriched.append(
            {
                "sku": item["sku"],
                "name": item["name"],
                "category": item["category"],
                "quantity_on_hand": item["quantity_on_hand"],
                "stock_qty": item["quantity_on_hand"],
                "reserved_quantity": item["reserved_quantity"],
                "available_quantity": item["available_quantity"],
                "reorder_threshold": item["reorder_threshold"],
                "warehouse_location": item["warehouse_location"],
                "low_stock": item["low_stock"],
                "needs_restock": item["low_stock"],
                "recommended_reorder_qty": (deficit + item["reorder_threshold"])
                if item["low_stock"]
                else 0,
            }
        )

    low_count = sum(1 for i in enriched if i["low_stock"])
    return {
        "feed": "agent_inventory",
        "generated_at": datetime.utcnow().isoformat(),
        "actor": actor.model_dump(),
        "total_skus": len(enriched),
        "low_stock_skus": low_count,
        "inventory": enriched,
    }


@app.patch("/api/agent/inventory/{sku}", tags=["agent-feeds"])
def agent_update_inventory(
    sku: str,
    payload: InventoryPatchRequest,
    actor: Actor = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Allow authorized agents (admin, inventory_manager) to mutate inventory stock."""
    return _apply_inventory_patch(sku=sku, payload=payload, actor=actor, db=db)


@app.get("/api/agent/sales", tags=["agent-feeds"])
def agent_sales_feed(
    channel: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    limit: int = Query(default=25, ge=1, le=200),
    actor: Actor = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Agent-ready sales summary aggregated by channel and category."""
    query = db.query(Sale)
    if channel:
        query = query.filter(func.lower(Sale.channel) == channel.strip().lower())
    if days is not None:
        cutoff = datetime.utcnow() - timedelta(days=days)
        query = query.filter(Sale.sold_at >= cutoff)

    sales = query.order_by(Sale.sold_at.desc()).all()
    total_revenue = round(sum(s.total_revenue for s in sales), 2)
    total_units = sum(s.quantity_sold for s in sales)

    by_channel: Dict[str, Dict[str, Any]] = {}
    for s in sales:
        bucket = by_channel.setdefault(
            s.channel, {"channel": s.channel, "orders": 0, "units_sold": 0, "revenue": 0.0}
        )
        bucket["orders"] += 1
        bucket["units_sold"] += s.quantity_sold
        bucket["revenue"] = round(bucket["revenue"] + s.total_revenue, 2)

    channels_list = list(by_channel.values())
    return {
        "feed": "agent_sales",
        "generated_at": datetime.utcnow().isoformat(),
        "actor": actor.model_dump(),
        "summary": {
            "total_orders": len(sales),
            "total_units_sold": total_units,
            "total_revenue": total_revenue,
            "by_channel": channels_list,
            "revenue_by_channel": channels_list,
        },
        "revenue_by_channel": channels_list,
        "recent_sales": [
            {
                "order_id": s.order_id,
                "sku": s.sku,
                "channel": s.channel,
                "quantity_sold": s.quantity_sold,
                "unit_price": s.unit_price,
                "total_revenue": s.total_revenue,
                "sold_at": s.sold_at.isoformat(),
            }
            for s in sales[:limit]
        ],
    }
