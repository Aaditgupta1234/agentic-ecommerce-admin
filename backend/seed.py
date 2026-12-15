"""SQLAlchemy models and deterministic database seed script."""

import argparse
import hashlib
import os
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import pandas as pd
from passlib.context import CryptContext
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = REPO_ROOT / "sample-data"
INVENTORY_SEED_FILE = SAMPLE_DATA_DIR / "inventory_seed.xlsx"
SALES_SEED_FILE = SAMPLE_DATA_DIR / "sales_seed.csv"


def load_env_file() -> None:
    """Load key=value pairs from the repo-root .env file if present."""
    env_path = REPO_ROOT / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


load_env_file()


def resolve_database_url() -> str:
    """Resolve DATABASE_URL for SQLite (repo-root anchored) or PostgreSQL (psycopg2)."""
    raw_url = os.getenv("DATABASE_URL", "sqlite:///./ecommerce_admin.db").strip()
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg2://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + raw_url[len("postgresql://") :]
    if raw_url.startswith("sqlite:///./"):
        rel_path = raw_url[len("sqlite:///./") :]
        abs_path = (REPO_ROOT / rel_path).resolve()
        return f"sqlite:///{abs_path}"
    return raw_url


DATABASE_URL = resolve_database_url()
is_sqlite = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=not is_sqlite,
    future=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext user password with bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    return pwd_context.verify(plain_password, password_hash)


def hash_api_key(api_key: str) -> str:
    """Hash an agent API key using SHA-256."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(64), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    api_key_hash = Column(String(64), unique=True, nullable=False, index=True)
    role = Column(String(64), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    category = Column(String(128), nullable=False, index=True)
    unit_price = Column(Float, nullable=False)
    cost_price = Column(Float, nullable=False)
    reorder_threshold = Column(Integer, nullable=False, default=15)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    inventory = relationship(
        "Inventory",
        back_populates="product",
        uselist=False,
        cascade="all, delete-orphan",
    )
    sales = relationship(
        "Sale",
        back_populates="product",
        cascade="all, delete-orphan",
    )


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    sku = Column(String(64), unique=True, nullable=False, index=True)
    quantity_on_hand = Column(Integer, nullable=False, default=0)
    reserved_quantity = Column(Integer, nullable=False, default=0)
    warehouse_location = Column(String(128), nullable=False, default="WH-PDX-01")
    last_restocked_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    product = relationship("Product", back_populates="inventory")


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String(64), unique=True, nullable=False, index=True)
    product_id = Column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    sku = Column(String(64), nullable=False, index=True)
    channel = Column(String(64), nullable=False, index=True)
    quantity_sold = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    total_revenue = Column(Float, nullable=False)
    sold_at = Column(DateTime, nullable=False, index=True)

    product = relationship("Product", back_populates="sales")


DEMO_USERS: List[Dict[str, str]] = [
    {
        "email": "admin@demo.com",
        "full_name": "Alex Morgan (Admin)",
        "password": "Admin@123",
        "role": "admin",
    },
    {
        "email": "manager@demo.com",
        "full_name": "Jordan Taylor (Inventory Manager)",
        "password": "Manager@123",
        "role": "inventory_manager",
    },
    {
        "email": "analyst@demo.com",
        "full_name": "Casey Rivera (Analyst)",
        "password": "Analyst@123",
        "role": "analyst",
    },
]

DEMO_AGENTS: List[Dict[str, str]] = [
    {
        "name": "Ops-Agent-Full",
        "api_key": "agent_live_admin_key_2026",
        "role": "inventory_manager",
    },
    {
        "name": "Auditor-Agent-ReadOnly",
        "api_key": "agent_live_analyst_key_2026",
        "role": "analyst",
    },
]

NIKE_PRODUCTS: List[Dict[str, object]] = [
    {
        "sku": "NKE-PEG41-BLK-10",
        "name": "Nike Air Zoom Pegasus 41",
        "category": "Running Footwear",
        "unit_price": 140.00,
        "cost_price": 62.00,
        "reorder_threshold": 25,
        "quantity_on_hand": 84,
        "reserved_quantity": 6,
        "warehouse_location": "WH-PDX-A1",
    },
    {
        "sku": "NKE-VFLY3-WHT-09",
        "name": "Nike Vaporfly 3 Race",
        "category": "Running Footwear",
        "unit_price": 260.00,
        "cost_price": 115.00,
        "reorder_threshold": 15,
        "quantity_on_hand": 9,
        "reserved_quantity": 2,
        "warehouse_location": "WH-PDX-A2",
    },
    {
        "sku": "NKE-INV3-BLU-10",
        "name": "Nike Invincible 3",
        "category": "Running Footwear",
        "unit_price": 180.00,
        "cost_price": 80.00,
        "reorder_threshold": 20,
        "quantity_on_hand": 42,
        "reserved_quantity": 4,
        "warehouse_location": "WH-PDX-A1",
    },
    {
        "sku": "NKE-AFLY3-ORG-09",
        "name": "Nike Alphafly 3",
        "category": "Running Footwear",
        "unit_price": 285.00,
        "cost_price": 128.00,
        "reorder_threshold": 12,
        "quantity_on_hand": 6,
        "reserved_quantity": 1,
        "warehouse_location": "WH-PDX-A3",
    },
    {
        "sku": "NKE-INF4-GRY-11",
        "name": "Nike InfinityRN 4",
        "category": "Running Footwear",
        "unit_price": 160.00,
        "cost_price": 72.00,
        "reorder_threshold": 18,
        "quantity_on_hand": 53,
        "reserved_quantity": 3,
        "warehouse_location": "WH-MEM-B1",
    },
    {
        "sku": "NKE-AM90-WHT-10",
        "name": "Nike Air Max 90",
        "category": "Lifestyle Footwear",
        "unit_price": 130.00,
        "cost_price": 56.00,
        "reorder_threshold": 30,
        "quantity_on_hand": 112,
        "reserved_quantity": 10,
        "warehouse_location": "WH-MEM-B2",
    },
    {
        "sku": "NKE-AF107-WHT-09",
        "name": "Nike Air Force 1 '07",
        "category": "Lifestyle Footwear",
        "unit_price": 115.00,
        "cost_price": 48.00,
        "reorder_threshold": 40,
        "quantity_on_hand": 145,
        "reserved_quantity": 14,
        "warehouse_location": "WH-MEM-B2",
    },
    {
        "sku": "NKE-DUNK-PND-10",
        "name": "Nike Dunk Low Retro Panda",
        "category": "Lifestyle Footwear",
        "unit_price": 115.00,
        "cost_price": 49.00,
        "reorder_threshold": 35,
        "quantity_on_hand": 18,
        "reserved_quantity": 5,
        "warehouse_location": "WH-PDX-B4",
    },
    {
        "sku": "NKE-AM270-BLK-10",
        "name": "Nike Air Max 270",
        "category": "Lifestyle Footwear",
        "unit_price": 160.00,
        "cost_price": 70.00,
        "reorder_threshold": 20,
        "quantity_on_hand": 64,
        "reserved_quantity": 4,
        "warehouse_location": "WH-MEM-B3",
    },
    {
        "sku": "NKE-BLZ77-VNT-09",
        "name": "Nike Blazer Mid '77 Vintage",
        "category": "Lifestyle Footwear",
        "unit_price": 105.00,
        "cost_price": 45.00,
        "reorder_threshold": 22,
        "quantity_on_hand": 38,
        "reserved_quantity": 2,
        "warehouse_location": "WH-MEM-B1",
    },
    {
        "sku": "NKE-LEBRON21-PRP-11",
        "name": "Nike LeBron XXI",
        "category": "Basketball Footwear",
        "unit_price": 200.00,
        "cost_price": 88.00,
        "reorder_threshold": 15,
        "quantity_on_hand": 29,
        "reserved_quantity": 3,
        "warehouse_location": "WH-MEM-C1",
    },
    {
        "sku": "NKE-KD17-RED-10",
        "name": "Nike KD 17",
        "category": "Basketball Footwear",
        "unit_price": 150.00,
        "cost_price": 67.00,
        "reorder_threshold": 18,
        "quantity_on_hand": 11,
        "reserved_quantity": 2,
        "warehouse_location": "WH-MEM-C1",
    },
    {
        "sku": "NKE-KOBE8-WHT-10",
        "name": "Nike Kobe 8 Protro",
        "category": "Basketball Footwear",
        "unit_price": 190.00,
        "cost_price": 84.00,
        "reorder_threshold": 15,
        "quantity_on_hand": 4,
        "reserved_quantity": 2,
        "warehouse_location": "WH-PDX-C2",
    },
    {
        "sku": "NKE-JA2-BLU-09",
        "name": "Nike Ja 2",
        "category": "Basketball Footwear",
        "unit_price": 120.00,
        "cost_price": 52.00,
        "reorder_threshold": 25,
        "quantity_on_hand": 58,
        "reserved_quantity": 6,
        "warehouse_location": "WH-MEM-C2",
    },
    {
        "sku": "NKE-MET9-BLK-10",
        "name": "Nike Metcon 9",
        "category": "Training & Gym",
        "unit_price": 150.00,
        "cost_price": 66.00,
        "reorder_threshold": 20,
        "quantity_on_hand": 47,
        "reserved_quantity": 3,
        "warehouse_location": "WH-PDX-D1",
    },
    {
        "sku": "NKE-FREE-TR6-GRY",
        "name": "Nike Free Metcon 6",
        "category": "Training & Gym",
        "unit_price": 120.00,
        "cost_price": 53.00,
        "reorder_threshold": 20,
        "quantity_on_hand": 36,
        "reserved_quantity": 2,
        "warehouse_location": "WH-PDX-D1",
    },
    {
        "sku": "NKE-ROM4-BLK-10",
        "name": "Nike Romaleos 4 Weightlifting",
        "category": "Training & Gym",
        "unit_price": 200.00,
        "cost_price": 92.00,
        "reorder_threshold": 10,
        "quantity_on_hand": 14,
        "reserved_quantity": 1,
        "warehouse_location": "WH-PDX-D2",
    },
    {
        "sku": "NKE-TF-HD-BLK-L",
        "name": "Nike Sportswear Tech Fleece Hoodie",
        "category": "Apparel",
        "unit_price": 130.00,
        "cost_price": 52.00,
        "reorder_threshold": 30,
        "quantity_on_hand": 76,
        "reserved_quantity": 8,
        "warehouse_location": "WH-MEM-E1",
    },
    {
        "sku": "NKE-TF-JG-GRY-M",
        "name": "Nike Sportswear Tech Fleece Joggers",
        "category": "Apparel",
        "unit_price": 115.00,
        "cost_price": 46.00,
        "reorder_threshold": 28,
        "quantity_on_hand": 21,
        "reserved_quantity": 4,
        "warehouse_location": "WH-MEM-E1",
    },
    {
        "sku": "NKE-DF-TEE-NVY-L",
        "name": "Nike Dri-FIT Legend Training Tee",
        "category": "Apparel",
        "unit_price": 35.00,
        "cost_price": 12.00,
        "reorder_threshold": 50,
        "quantity_on_hand": 190,
        "reserved_quantity": 15,
        "warehouse_location": "WH-MEM-E2",
    },
    {
        "sku": "NKE-PR-SHRT-BLK-M",
        "name": "Nike Pro Dri-FIT Compression Shorts",
        "category": "Apparel",
        "unit_price": 38.00,
        "cost_price": 14.00,
        "reorder_threshold": 45,
        "quantity_on_hand": 132,
        "reserved_quantity": 9,
        "warehouse_location": "WH-MEM-E2",
    },
    {
        "sku": "NKE-WNDR-JKT-OLV-L",
        "name": "Nike Windrunner Running Jacket",
        "category": "Apparel",
        "unit_price": 110.00,
        "cost_price": 44.00,
        "reorder_threshold": 20,
        "quantity_on_hand": 12,
        "reserved_quantity": 2,
        "warehouse_location": "WH-PDX-E3",
    },
    {
        "sku": "NKE-BRSL-BP-BLK",
        "name": "Nike Brasilia 9.5 Training Backpack",
        "category": "Accessories",
        "unit_price": 45.00,
        "cost_price": 17.00,
        "reorder_threshold": 35,
        "quantity_on_hand": 88,
        "reserved_quantity": 5,
        "warehouse_location": "WH-MEM-F1",
    },
    {
        "sku": "NKE-EVRY-SCK-3PK",
        "name": "Nike Everyday Plus Cushioned Socks (3-Pack)",
        "category": "Accessories",
        "unit_price": 22.00,
        "cost_price": 7.50,
        "reorder_threshold": 60,
        "quantity_on_hand": 240,
        "reserved_quantity": 20,
        "warehouse_location": "WH-MEM-F2",
    },
    {
        "sku": "NKE-HRG-CAP-BLK",
        "name": "Nike Dri-FIT Club Unstructured Cap",
        "category": "Accessories",
        "unit_price": 28.00,
        "cost_price": 10.00,
        "reorder_threshold": 40,
        "quantity_on_hand": 27,
        "reserved_quantity": 3,
        "warehouse_location": "WH-MEM-F2",
    },
]

CHANNELS: List[str] = ["D2C Web", "Mobile App", "Marketplace"]


def fetch_shopify_products(
    brand_url: str, limit: int = 25
) -> Optional[List[Dict[str, object]]]:
    """Pull up to `limit` products from a Shopify store's public /products.json endpoint."""
    cleaned = brand_url.strip().rstrip("/")
    if not cleaned:
        return None
    if cleaned.endswith("/products.json"):
        endpoint = f"{cleaned}?limit={limit}"
    elif "/products.json?" in cleaned:
        endpoint = cleaned
    else:
        endpoint = f"{cleaned}/products.json?limit={limit}"

    try:
        response = httpx.get(
            endpoint,
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": "agentic-ecommerce-admin/1.0"},
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        print(
            f"Warning: Unable to fetch live Shopify catalog from '{endpoint}' ({exc}). "
            "Falling back to built-in 25-item Nike D2C catalog."
        )
        return None

    raw_products = payload.get("products") if isinstance(payload, dict) else None
    if not isinstance(raw_products, list) or not raw_products:
        print(
            f"Warning: Empty or unexpected Shopify catalog payload from '{endpoint}'. "
            "Falling back to built-in 25-item Nike D2C catalog."
        )
        return None

    rng = random.Random(2026)
    warehouses = ["WH-PDX-A1", "WH-PDX-A2", "WH-MEM-B1", "WH-MEM-B2", "WH-MEM-C1"]
    seen_skus = set()
    mapped: List[Dict[str, object]] = []

    for idx, prod in enumerate(raw_products[:limit], start=1):
        title = str(prod.get("title") or f"Brand Product {idx}").strip()
        category = str(prod.get("product_type") or "").strip()
        if not category:
            tags = prod.get("tags")
            if isinstance(tags, list) and tags:
                category = str(tags[0]).strip()
            else:
                category = "D2C Catalog"

        variants = prod.get("variants") or []
        primary_variant = variants[0] if isinstance(variants, list) and variants else {}

        raw_sku = str(primary_variant.get("sku") or "").strip().upper()
        if not raw_sku:
            handle = str(prod.get("handle") or f"ITEM-{idx}").upper().replace("_", "-")
            raw_sku = f"SHP-{handle[:20]}-{idx:02d}"
        if raw_sku in seen_skus:
            raw_sku = f"{raw_sku[:54]}-{idx:02d}"
        seen_skus.add(raw_sku)

        try:
            unit_price = float(primary_variant.get("price") or 0)
        except (TypeError, ValueError):
            unit_price = 0.0
        if unit_price <= 0:
            unit_price = 65.0

        cost_price = round(unit_price * 0.45, 2)
        reorder_threshold = rng.choice([15, 20, 25, 30])
        # Ensure a realistic mix of low-stock and healthy-stock SKUs
        quantity_on_hand = (
            rng.randint(3, reorder_threshold - 2)
            if idx % 4 == 0
            else rng.randint(reorder_threshold + 5, 140)
        )
        reserved_quantity = min(rng.randint(0, 6), max(quantity_on_hand - 1, 0))

        mapped.append(
            {
                "sku": raw_sku,
                "name": title[:255],
                "category": category[:128],
                "unit_price": round(unit_price, 2),
                "cost_price": cost_price,
                "reorder_threshold": reorder_threshold,
                "quantity_on_hand": quantity_on_hand,
                "reserved_quantity": reserved_quantity,
                "warehouse_location": warehouses[(idx - 1) % len(warehouses)],
            }
        )

    print(f"Fetched {len(mapped)} live products from {endpoint}")
    return mapped


def seed_database(
    reset_sales: bool = False,
    brand_url: Optional[str] = None,
    limit: int = 25,
) -> None:
    """Create tables, seed users/agents/products/inventory/sales, and export sample-data."""
    Base.metadata.create_all(bind=engine)
    SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)

    target_brand = (brand_url or os.getenv("BRAND_URL", "")).strip() or None
    catalog_items = (
        fetch_shopify_products(target_brand, limit=limit) if target_brand else None
    ) or NIKE_PRODUCTS

    session = SessionLocal()
    try:
        for user_data in DEMO_USERS:
            existing_user = (
                session.query(User).filter(User.email == user_data["email"]).first()
            )
            if existing_user is None:
                session.add(
                    User(
                        email=user_data["email"],
                        full_name=user_data["full_name"],
                        password_hash=hash_password(user_data["password"]),
                        role=user_data["role"],
                        is_active=True,
                    )
                )
            else:
                existing_user.full_name = user_data["full_name"]
                existing_user.password_hash = hash_password(user_data["password"])
                existing_user.role = user_data["role"]
                existing_user.is_active = True

        for agent_data in DEMO_AGENTS:
            key_hash = hash_api_key(agent_data["api_key"])
            existing_agent = (
                session.query(Agent).filter(Agent.name == agent_data["name"]).first()
            )
            if existing_agent is None:
                session.add(
                    Agent(
                        name=agent_data["name"],
                        api_key_hash=key_hash,
                        role=agent_data["role"],
                        is_active=True,
                    )
                )
            else:
                existing_agent.api_key_hash = key_hash
                existing_agent.role = agent_data["role"]
                existing_agent.is_active = True

        session.flush()

        products_by_sku: Dict[str, Product] = {}
        now = datetime.utcnow()
        for item in catalog_items:
            sku = str(item["sku"])
            product = session.query(Product).filter(Product.sku == sku).first()
            if product is None:
                product = Product(
                    sku=sku,
                    name=str(item["name"]),
                    category=str(item["category"]),
                    unit_price=float(item["unit_price"]),
                    cost_price=float(item["cost_price"]),
                    reorder_threshold=int(item["reorder_threshold"]),
                    is_active=True,
                )
                session.add(product)
                session.flush()
            else:
                product.name = str(item["name"])
                product.category = str(item["category"])
                product.unit_price = float(item["unit_price"])
                product.cost_price = float(item["cost_price"])
                product.reorder_threshold = int(item["reorder_threshold"])
                product.is_active = True

            inv = session.query(Inventory).filter(Inventory.sku == sku).first()
            if inv is None:
                inv = Inventory(
                    product_id=product.id,
                    sku=sku,
                    quantity_on_hand=int(item["quantity_on_hand"]),
                    reserved_quantity=int(item["reserved_quantity"]),
                    warehouse_location=str(item["warehouse_location"]),
                    last_restocked_at=now - timedelta(days=5),
                )
                session.add(inv)
            else:
                inv.product_id = product.id
                inv.quantity_on_hand = int(item["quantity_on_hand"])
                inv.reserved_quantity = int(item["reserved_quantity"])
                inv.warehouse_location = str(item["warehouse_location"])

            products_by_sku[sku] = product

        session.flush()

        if reset_sales:
            session.query(Sale).delete()
            session.flush()

        existing_sales_count = session.query(Sale).count()
        if existing_sales_count == 0:
            rng = random.Random(2026)
            sku_list = list(products_by_sku.keys())
            channel_weights = [0.48, 0.34, 0.18]
            base_time = now.replace(minute=0, second=0, microsecond=0)

            for idx in range(1, 101):
                sku = (
                    sku_list[(idx - 1) % len(sku_list)]
                    if idx <= 25
                    else rng.choice(sku_list)
                )
                product = products_by_sku[sku]
                channel = rng.choices(CHANNELS, weights=channel_weights, k=1)[0]
                qty = rng.randint(1, 5)
                days_ago = rng.randint(0, 45)
                hours_ago = rng.randint(0, 23)
                sold_at = base_time - timedelta(days=days_ago, hours=hours_ago)
                total_revenue = round(qty * product.unit_price, 2)

                session.add(
                    Sale(
                        order_id=f"ORD-2026-{1000 + idx}",
                        product_id=product.id,
                        sku=sku,
                        channel=channel,
                        quantity_sold=qty,
                        unit_price=product.unit_price,
                        total_revenue=total_revenue,
                        sold_at=sold_at,
                    )
                )

        session.commit()

        export_seed_files(session)
        print(
            f"Seeded {len(DEMO_USERS)} users, {len(DEMO_AGENTS)} agents, "
            f"{len(catalog_items)} products, and {session.query(Sale).count()} sales rows."
        )
        print(f"Exported: {INVENTORY_SEED_FILE}")
        print(f"Exported: {SALES_SEED_FILE}")
    finally:
        session.close()


def export_seed_files(session) -> None:
    """Export inventory_seed.xlsx and sales_seed.csv from current DB records."""
    rows_inv = (
        session.query(Product, Inventory)
        .join(Inventory, Product.id == Inventory.product_id)
        .order_by(Product.id.asc())
        .all()
    )
    inv_records = [
        {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "unit_price": p.unit_price,
            "cost_price": p.cost_price,
            "reorder_threshold": p.reorder_threshold,
            "quantity_on_hand": inv.quantity_on_hand,
            "reserved_quantity": inv.reserved_quantity,
            "available_quantity": max(inv.quantity_on_hand - inv.reserved_quantity, 0),
            "warehouse_location": inv.warehouse_location,
            "low_stock": inv.quantity_on_hand < p.reorder_threshold,
        }
        for p, inv in rows_inv
    ]
    inv_df = pd.DataFrame(inv_records)
    inv_df.to_excel(INVENTORY_SEED_FILE, index=False, engine="openpyxl")

    sales_rows = session.query(Sale).order_by(Sale.sold_at.desc(), Sale.id.asc()).all()
    sales_records = [
        {
            "order_id": s.order_id,
            "sku": s.sku,
            "channel": s.channel,
            "quantity_sold": s.quantity_sold,
            "unit_price": s.unit_price,
            "total_revenue": s.total_revenue,
            "sold_at": s.sold_at.isoformat(),
        }
        for s in sales_rows
    ]
    sales_df = pd.DataFrame(sales_records)
    sales_df.to_csv(SALES_SEED_FILE, index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Seed users, agents, products, inventory, and sales data."
    )
    parser.add_argument(
        "--brand-url",
        type=str,
        default=None,
        help="Optional Shopify store URL to pull /products.json?limit=25 from.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Maximum number of products to pull from Shopify /products.json.",
    )
    parser.add_argument(
        "--reset-sales",
        action="store_true",
        help="Clear and regenerate historical sales records.",
    )
    args = parser.parse_args()
    seed_database(
        reset_sales=args.reset_sales,
        brand_url=args.brand_url,
        limit=args.limit,
    )
