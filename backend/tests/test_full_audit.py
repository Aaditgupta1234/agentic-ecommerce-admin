"""Comprehensive end-to-end and edge-case test suite across Phases 1-4."""

import asyncio
import importlib.util
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import httpx
import jwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use an isolated temporary SQLite database for deterministic test runs
_TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.name}"
os.environ["JWT_SECRET"] = "test-jwt-secret-2026-min-32-bytes-len"

import seed  # noqa: E402
from app.main import JWT_ALGORITHM, JWT_SECRET, app  # noqa: E402

seed.seed_database(reset_sales=True)
client = TestClient(app)


@pytest.fixture(scope="module")
def tokens() -> Dict[str, str]:
    """Authenticate the 3 seeded human roles and return JWT tokens."""
    creds = {
        "admin": ("admin@demo.com", "Admin@123"),
        "inventory_manager": ("manager@demo.com", "Manager@123"),
        "analyst": ("analyst@demo.com", "Analyst@123"),
    }
    out: Dict[str, str] = {}
    for role, (email, password) in creds.items():
        res = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert res.status_code == 200, res.text
        out[role] = res.json()["access_token"]
    return out


# =============================================================================
# Suite 1: Authentication & Token Edge Cases
# =============================================================================


def test_suite1_valid_human_logins_and_jwt_claims(tokens: Dict[str, str]) -> None:
    expected = {
        "admin": "admin@demo.com",
        "inventory_manager": "manager@demo.com",
        "analyst": "analyst@demo.com",
    }
    for role, token in tokens.items():
        claims = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        assert claims["role"] == role
        assert claims["actor_type"] == "human"
        assert claims["identifier"] == expected[role]


@pytest.mark.parametrize(
    "email,password",
    [
        ("admin@demo.com", "WrongPassword!"),
        ("nonexistent@demo.com", "Admin@123"),
        ("' OR 1=1 --", "' OR 1=1 --"),
        ("admin@demo.com' OR '1'='1", "anything"),
    ],
)
def test_suite1_invalid_and_sqli_logins_return_401(email: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 401


def test_suite1_missing_malformed_and_expired_jwt_return_401() -> None:
    assert client.get("/api/products").status_code == 401
    assert (
        client.get(
            "/api/products", headers={"Authorization": "Bearer invalid.token.here"}
        ).status_code
        == 401
    )

    expired_token = jwt.encode(
        {
            "sub": "user:1",
            "actor_type": "human",
            "identifier": "admin@demo.com",
            "role": "admin",
            "display_name": "Expired",
            "exp": datetime.utcnow() - timedelta(minutes=5),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    assert (
        client.get(
            "/api/products", headers={"Authorization": f"Bearer {expired_token}"}
        ).status_code
        == 401
    )


def test_suite1_agent_login_valid_and_invalid() -> None:
    ok = client.post(
        "/api/agent/login",
        headers={"X-Agent-API-Key": "agent_live_admin_key_2026"},
    )
    assert ok.status_code == 200
    assert ok.json()["actor"]["role"] == "inventory_manager"

    bad = client.post(
        "/api/agent/login",
        headers={"X-Agent-API-Key": "invalid_agent_key"},
    )
    assert bad.status_code == 401

    missing = client.post("/api/agent/login")
    assert missing.status_code == 401


# =============================================================================
# Suite 2: Strict RBAC Matrix & Privilege Escalation Edge Cases
# =============================================================================


def test_suite2_analyst_human_and_agent_strictly_read_only(
    tokens: Dict[str, str],
) -> None:
    auth_headers_list = [
        {"Authorization": f"Bearer {tokens['analyst']}"},
        {"X-Agent-API-Key": "agent_live_analyst_key_2026"},
    ]
    for headers in auth_headers_list:
        assert client.get("/api/products", headers=headers).status_code == 200
        assert (
            client.get("/api/excel/download?format=csv", headers=headers).status_code
            == 200
        )
        assert client.get("/api/agent/catalog", headers=headers).status_code == 200
        assert client.get("/api/agent/inventory", headers=headers).status_code == 200
        assert client.get("/api/agent/sales", headers=headers).status_code == 200

        assert (
            client.post(
                "/api/products",
                headers=headers,
                json={
                    "sku": "RBAC-BLK-01",
                    "name": "Blocked",
                    "category": "Apparel",
                    "unit_price": 50.0,
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/inventory/NKE-PEG41-BLK-10",
                headers=headers,
                json={"delta": 1},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/agent/inventory/NKE-PEG41-BLK-10",
                headers=headers,
                json={"delta": 1},
            ).status_code
            == 403
        )
        assert (
            client.delete("/api/products/NKE-PEG41-BLK-10", headers=headers).status_code
            == 403
        )
        assert (
            client.post(
                "/api/excel/upload",
                headers=headers,
                files={"file": ("test.csv", b"sku,name,category,unit_price\n", "text/csv")},
            ).status_code
            == 403
        )


def test_suite2_inventory_manager_and_admin_crud_matrix(
    tokens: Dict[str, str],
) -> None:
    mgr_headers = {"Authorization": f"Bearer {tokens['inventory_manager']}"}
    agent_mgr_headers = {"X-Agent-API-Key": "agent_live_admin_key_2026"}
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    test_sku = "NKE-RBAC-TEST-01"
    create_res = client.post(
        "/api/products",
        headers=mgr_headers,
        json={
            "sku": test_sku,
            "name": "RBAC Test Sneaker",
            "category": "Running Footwear",
            "unit_price": 125.0,
            "quantity_on_hand": 20,
        },
    )
    assert create_res.status_code == 201

    patch_res = client.patch(
        f"/api/inventory/{test_sku}",
        headers=agent_mgr_headers,
        json={"quantity_on_hand": 35},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["item"]["quantity_on_hand"] == 35

    # Delete strictly forbidden for manager human and manager agent
    assert client.delete(f"/api/products/{test_sku}", headers=mgr_headers).status_code == 403
    assert (
        client.delete(f"/api/products/{test_sku}", headers=agent_mgr_headers).status_code
        == 403
    )

    # Delete allowed for admin, subsequent GET returns 404
    assert client.delete(f"/api/products/{test_sku}", headers=admin_headers).status_code == 200
    assert client.get(f"/api/products/{test_sku}", headers=admin_headers).status_code == 404


# =============================================================================
# Suite 3: Inventory & Product Boundary Edge Cases
# =============================================================================


def test_suite3_inventory_and_product_boundaries(tokens: Dict[str, str]) -> None:
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # 1. Duplicate SKU -> 409
    dup = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "NKE-PEG41-BLK-10",
            "name": "Duplicate",
            "category": "Running Footwear",
            "unit_price": 140.0,
        },
    )
    assert dup.status_code == 409

    # 2. Negative stock_qty or negative unit_price -> 422
    neg_stock = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "NKE-NEG-01",
            "name": "Neg Stock",
            "category": "Apparel",
            "unit_price": 50.0,
            "stock_qty": -5,
        },
    )
    assert neg_stock.status_code == 422

    neg_price = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "NKE-NEG-02",
            "name": "Neg Price",
            "category": "Apparel",
            "unit_price": -100.0,
        },
    )
    assert neg_price.status_code == 422

    neg_patch = client.patch(
        "/api/inventory/NKE-PEG41-BLK-10",
        headers=admin_headers,
        json={"stock_qty": -5},
    )
    assert neg_patch.status_code == 422

    # 3. Zero stock succeeds and flags low_stock: True
    zero_sku = "NKE-ZERO-STOCK-01"
    created = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": zero_sku,
            "name": "Zero Stock Item",
            "category": "Accessories",
            "unit_price": 25.0,
            "reorder_threshold": 0,
            "stock_qty": 0,
        },
    )
    assert created.status_code == 201
    assert created.json()["item"]["quantity_on_hand"] == 0
    assert created.json()["item"]["low_stock"] is True
    client.delete(f"/api/products/{zero_sku}", headers=admin_headers)

    # 4. Non-existent SKU on PATCH & DELETE -> 404
    assert (
        client.patch(
            "/api/inventory/DOES-NOT-EXIST",
            headers=admin_headers,
            json={"quantity_on_hand": 10},
        ).status_code
        == 404
    )
    assert (
        client.delete("/api/products/DOES-NOT-EXIST", headers=admin_headers).status_code
        == 404
    )


# =============================================================================
# Suite 4: Excel & CSV Upload/Download Edge Cases
# =============================================================================


def test_suite4_excel_download_and_bulk_upsert(tokens: Dict[str, str]) -> None:
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # Download xlsx & csv
    xlsx_res = client.get("/api/excel/download?format=xlsx", headers=admin_headers)
    assert xlsx_res.status_code == 200
    df_xlsx = pd.read_excel(io.BytesIO(xlsx_res.content), engine="openpyxl")
    assert len(df_xlsx) >= 25
    assert {"sku", "name", "category", "unit_price"}.issubset(set(df_xlsx.columns))

    csv_res = client.get("/api/excel/download?format=csv", headers=admin_headers)
    assert csv_res.status_code == 200
    df_csv = pd.read_csv(io.BytesIO(csv_res.content))
    assert len(df_csv) >= 25

    # Upload xlsx updating existing SKU & inserting new SKU
    new_sku = "NKE-EXCEL-NEW-01"
    up_df = pd.DataFrame(
        [
            {
                "sku": "NKE-PEG41-BLK-10",
                "name": "Nike Air Zoom Pegasus 41",
                "category": "Running Footwear",
                "unit_price": 140.0,
                "quantity_on_hand": 99,
            },
            {
                "sku": new_sku,
                "name": "Nike Excel Imported Shoe",
                "category": "Running Footwear",
                "unit_price": 155.0,
                "stock_qty": 44,
            },
        ]
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        up_df.to_excel(writer, index=False)
    buf.seek(0)

    up_res = client.post(
        "/api/excel/upload",
        headers=admin_headers,
        files={
            "file": (
                "bulk.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_res.status_code == 200
    body = up_res.json()
    assert body["updated"] == 1
    assert body["created"] == 1

    # Verify DB state & restore
    got_existing = client.get("/api/products/NKE-PEG41-BLK-10", headers=admin_headers)
    assert got_existing.json()["item"]["quantity_on_hand"] == 99
    got_new = client.get(f"/api/products/{new_sku}", headers=admin_headers)
    assert got_new.status_code == 200
    assert got_new.json()["item"]["quantity_on_hand"] == 44

    client.patch(
        "/api/inventory/NKE-PEG41-BLK-10",
        headers=admin_headers,
        json={"quantity_on_hand": 84},
    )
    client.delete(f"/api/products/{new_sku}", headers=admin_headers)


def test_suite4_excel_upload_corrupt_and_invalid_files(tokens: Dict[str, str]) -> None:
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # 1. Empty 0-byte file
    res_empty = client.post(
        "/api/excel/upload",
        headers=admin_headers,
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert res_empty.status_code == 400

    # 2. Unsupported file extension
    res_txt = client.post(
        "/api/excel/upload",
        headers=admin_headers,
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert res_txt.status_code == 400

    # 3. Missing required columns (missing unit_price)
    res_missing = client.post(
        "/api/excel/upload",
        headers=admin_headers,
        files={
            "file": (
                "missing.csv",
                b"sku,name,category\nNKE-X,Test,Apparel\n",
                "text/csv",
            )
        },
    )
    assert res_missing.status_code == 400

    # 4. Corrupt/invalid numeric cell (stock_qty = "abc") -> must be 400, never 500
    res_corrupt = client.post(
        "/api/excel/upload",
        headers=admin_headers,
        files={
            "file": (
                "corrupt.csv",
                b"sku,name,category,unit_price,stock_qty\nNKE-BAD,Bad Row,Apparel,45,abc\n",
                "text/csv",
            )
        },
    )
    assert res_corrupt.status_code == 400


# =============================================================================
# Suite 5: Gemini Prompt Engine & Destructive Gate Edge Cases
# =============================================================================


def _mock_gemini_response(plan_dict: Dict[str, Any]) -> MagicMock:
    resp = MagicMock()
    resp.parsed = None
    resp.text = json.dumps(plan_dict)
    return resp


def test_suite5_prompt_engine_and_destructive_gate(tokens: Dict[str, str]) -> None:
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}
    mgr_headers = {"Authorization": f"Bearer {tokens['inventory_manager']}"}
    ana_headers = {"Authorization": f"Bearer {tokens['analyst']}"}

    with patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"}), patch(
        "app.main.genai.Client"
    ) as mock_client_cls:
        mock_models = mock_client_cls.return_value.models

        # 1. Read query
        mock_models.generate_content.return_value = _mock_gemini_response(
            {
                "action_type": "db_crud",
                "summary": "Low stock Running Footwear",
                "crud_operation": "read",
                "category": "Running Footwear",
                "low_stock_only": True,
            }
        )
        r1 = client.post(
            "/api/prompt",
            headers=ana_headers,
            json={"prompt": "Show low stock Running Footwear"},
        )
        assert r1.status_code == 200
        assert r1.json()["count"] >= 1
        assert all(i["category"] == "Running Footwear" for i in r1.json()["items"])

        # 2. Stock update query -> allowed for admin, 403 for analyst
        mock_models.generate_content.return_value = _mock_gemini_response(
            {
                "action_type": "db_crud",
                "summary": "Set stock of NKE-PEG41-BLK-10 to 95",
                "crud_operation": "update",
                "sku": "NKE-PEG41-BLK-10",
                "quantity_on_hand": 95,
            }
        )
        r2_ana = client.post(
            "/api/prompt",
            headers=ana_headers,
            json={"prompt": "Set stock of NKE-PEG41-BLK-10 to 95"},
        )
        assert r2_ana.status_code == 403

        r2_adm = client.post(
            "/api/prompt",
            headers=admin_headers,
            json={"prompt": "Set stock of NKE-PEG41-BLK-10 to 95"},
        )
        assert r2_adm.status_code == 200
        assert r2_adm.json()["item"]["quantity_on_hand"] == 95
        client.patch(
            "/api/inventory/NKE-PEG41-BLK-10",
            headers=admin_headers,
            json={"quantity_on_hand": 84},
        )

        # 3. Destructive delete prompt gate
        del_sku = "NKE-PROMPT-DEL-01"
        client.post(
            "/api/products",
            headers=admin_headers,
            json={
                "sku": del_sku,
                "name": "Temp Prompt Delete",
                "category": "Accessories",
                "unit_price": 20.0,
            },
        )
        mock_models.generate_content.return_value = _mock_gemini_response(
            {
                "action_type": "db_crud",
                "summary": f"Delete product {del_sku}",
                "crud_operation": "delete",
                "sku": del_sku,
            }
        )
        # Without confirm_destructive -> requires_confirmation: True, NOT deleted
        r3_gate = client.post(
            "/api/prompt",
            headers=admin_headers,
            json={"prompt": f"Delete product {del_sku}"},
        )
        assert r3_gate.status_code == 200
        assert r3_gate.json()["requires_confirmation"] is True
        assert client.get(f"/api/products/{del_sku}", headers=admin_headers).status_code == 200

        # With confirm_destructive=True as analyst or inventory_manager -> 403
        for denied_headers in (ana_headers, mgr_headers):
            r3_denied = client.post(
                "/api/prompt",
                headers=denied_headers,
                json={
                    "prompt": f"Delete product {del_sku}",
                    "confirm_destructive": True,
                    "pending_action": r3_gate.json()["pending_action"],
                },
            )
            assert r3_denied.status_code == 403

        # With confirm_destructive=True as admin -> deletes cleanly
        r3_ok = client.post(
            "/api/prompt",
            headers=admin_headers,
            json={
                "prompt": f"Delete product {del_sku}",
                "confirm_destructive": True,
                "pending_action": r3_gate.json()["pending_action"],
            },
        )
        assert r3_ok.status_code == 200
        assert r3_ok.json()["status"] == "executed"
        assert client.get(f"/api/products/{del_sku}", headers=admin_headers).status_code == 404

        # 4. Dashboard specs (bar & pie)
        for metric, chart_type in [
            ("stock_by_category", "bar"),
            ("revenue_by_channel", "pie"),
        ]:
            mock_models.generate_content.return_value = _mock_gemini_response(
                {
                    "action_type": "dashboard_spec",
                    "summary": f"Render {metric}",
                    "chart_type": chart_type,
                    "metric": metric,
                }
            )
            r4 = client.post(
                "/api/prompt",
                headers=ana_headers,
                json={"prompt": f"Generate {chart_type} chart for {metric}"},
            )
            assert r4.status_code == 200
            spec = r4.json()["dashboard_spec"]
            assert spec["chart_type"] == chart_type
            assert spec["x_key"]
            assert spec["y_key"]
            assert len(spec["data"]) > 0

        # 5. Ambiguous / nonsense prompt handled gracefully
        mock_models.generate_content.return_value = _mock_gemini_response(
            {
                "action_type": "clarification",
                "summary": "Could not map 'asdfghjkl 12345' to an inventory action.",
            }
        )
        r5 = client.post(
            "/api/prompt",
            headers=ana_headers,
            json={"prompt": "asdfghjkl 12345"},
        )
        assert r5.status_code == 200
        assert r5.json()["status"] == "clarification"


# =============================================================================
# Suite 6: Agent-Ready JSON Endpoints Edge Cases
# =============================================================================


def test_suite6_agent_json_feeds_and_dual_auth() -> None:
    # Exchange key for agent JWT
    login_res = client.post(
        "/api/agent/login",
        headers={"X-Agent-API-Key": "agent_live_analyst_key_2026"},
    )
    assert login_res.status_code == 200
    agent_jwt = login_res.json()["access_token"]

    header_sets = [
        {"X-Agent-API-Key": "agent_live_analyst_key_2026"},
        {"Authorization": f"Bearer {agent_jwt}"},
    ]

    for headers in header_sets:
        cat = client.get("/api/agent/catalog", headers=headers)
        assert cat.status_code == 200
        assert "products" in cat.json() and "sku" in cat.json()["products"][0]
        assert "<html" not in cat.text.lower()

        inv = client.get("/api/agent/inventory", headers=headers)
        assert inv.status_code == 200
        first_inv = inv.json()["inventory"][0]
        assert {"sku", "stock_qty", "needs_restock"}.issubset(first_inv.keys())

        sales = client.get("/api/agent/sales", headers=headers)
        assert sales.status_code == 200
        assert "revenue_by_channel" in sales.json()
        assert len(sales.json()["revenue_by_channel"]) == 3


# =============================================================================
# Suite 7: MCP Server Tool Execution & Failure Edge Cases
# =============================================================================


def test_suite7_mcp_server_tools_and_error_handling() -> None:
    mcp_spec = importlib.util.spec_from_file_location(
        "mcp_server_mod", REPO_ROOT / "mcp-server" / "server.py"
    )
    assert mcp_spec and mcp_spec.loader
    mcp_mod = importlib.util.module_from_spec(mcp_spec)
    mcp_spec.loader.exec_module(mcp_mod)

    # Route MCP's httpx.AsyncClient calls directly to our FastAPI ASGI app
    transport = httpx.ASGITransport(app=app)
    orig_async_client = httpx.AsyncClient

    def asgi_client_factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        kwargs.setdefault("base_url", "http://testserver")
        return orig_async_client(*args, **kwargs)

    async def _run_mcp_checks() -> None:
        with patch.object(mcp_mod, "BACKEND_URL", "http://testserver"), patch.object(
            mcp_mod, "AGENT_API_KEY", "agent_live_admin_key_2026"
        ), patch.object(mcp_mod.httpx, "AsyncClient", side_effect=asgi_client_factory):
            # 1. list_products filtered by Running Footwear & low_stock_only=True
            listed = await mcp_mod.list_products(
                category="Running Footwear", low_stock_only=True
            )
            assert listed["count"] >= 1
            assert all(
                item["category"] == "Running Footwear" and item["low_stock"] is True
                for item in listed["items"]
            )

            # 2. update_inventory_stock using new_stock_qty=90, verify DB, then restore
            updated = await mcp_mod.update_inventory_stock(
                sku="NKE-PEG41-BLK-10", new_stock_qty=90
            )
            assert updated["status"] == "updated"
            assert updated["item"]["quantity_on_hand"] == 90

            restored = await mcp_mod.update_inventory_stock(
                sku="NKE-PEG41-BLK-10", new_stock_qty=84
            )
            assert restored["item"]["quantity_on_hand"] == 84

            # 3. Invalid SKU returns structured error dict without crashing MCP server
            invalid = await mcp_mod.update_inventory_stock(
                sku="INVALID-SKU-999", new_stock_qty=10
            )
            assert invalid["error"] is True
            assert invalid["status_code"] == 404

    asyncio.run(_run_mcp_checks())
