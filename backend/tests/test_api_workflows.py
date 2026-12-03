from datetime import timedelta
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import create_access_token, decode_access_token, get_password_hash, verify_password
from app.core.database import Base
from app.dependencies.db import get_db
from app.main import app
from app.models.user import User, UserRole


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_env(db_session, client):
    manager = User(
        email="manager@example.com",
        hashed_password=get_password_hash("ManagerPass123!"),
        full_name="Alice Manager",
        role=UserRole.MANAGER,
        is_active=True,
    )
    staff_a = User(
        email="staffa@example.com",
        hashed_password=get_password_hash("StaffPass123!"),
        full_name="Bob Staff A",
        role=UserRole.STAFF,
        is_active=True,
    )
    staff_b = User(
        email="staffb@example.com",
        hashed_password=get_password_hash("StaffPass123!"),
        full_name="Carol Staff B",
        role=UserRole.STAFF,
        is_active=True,
    )
    db_session.add_all([manager, staff_a, staff_b])
    db_session.commit()
    for u in (manager, staff_a, staff_b):
        db_session.refresh(u)

    def auth_headers(email: str, password: str):
        res = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    mgr_h = auth_headers("manager@example.com", "ManagerPass123!")
    staff_a_h = auth_headers("staffa@example.com", "StaffPass123!")
    staff_b_h = auth_headers("staffb@example.com", "StaffPass123!")

    cat_res = client.post(
        "/api/v1/categories",
        json={"name": "Fasteners", "description": "Bolts and screws"},
        headers=mgr_h,
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    loc1 = client.post(
        "/api/v1/locations",
        json={"name": "Main Warehouse", "code": "WH-1"},
        headers=mgr_h,
    ).json()
    loc2 = client.post(
        "/api/v1/locations",
        json={"name": "Retail Floor", "code": "RF-1"},
        headers=mgr_h,
    ).json()
    loc3 = client.post(
        "/api/v1/locations",
        json={"name": "Site Depot", "code": "SD-1"},
        headers=mgr_h,
    ).json()

    # Assign staff_a to loc1 & loc2; staff_b to loc3 only
    assert (
        client.post(
            "/api/v1/admin/assignments",
            json={"staff_id": staff_a.id, "location_id": loc1["id"]},
            headers=mgr_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/admin/assignments",
            json={"staff_id": staff_a.id, "location_id": loc2["id"]},
            headers=mgr_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/admin/assignments",
            json={"staff_id": staff_b.id, "location_id": loc3["id"]},
            headers=mgr_h,
        ).status_code
        == 201
    )

    item = client.post(
        "/api/v1/items",
        json={
            "sku": "BOLT-M8",
            "name": "M8 Hex Bolt",
            "unit_of_measure": "pcs",
            "reorder_level": 15,
            "category_id": cat_id,
        },
        headers=mgr_h,
    ).json()

    return {
        "manager": manager,
        "staff_a": staff_a,
        "staff_b": staff_b,
        "mgr_h": mgr_h,
        "staff_a_h": staff_a_h,
        "staff_b_h": staff_b_h,
        "cat_id": cat_id,
        "loc1": loc1,
        "loc2": loc2,
        "loc3": loc3,
        "item": item,
    }


def test_security_uses_real_bcrypt_and_pyjwt():
    hashed = get_password_hash("SuperSecret123")
    assert hashed.startswith("$2")
    assert verify_password("SuperSecret123", hashed)
    assert not verify_password("WrongPassword", hashed)

    token = create_access_token("42")
    assert decode_access_token(token) == "42"
    tampered = token[:-4] + "abcd"
    assert decode_access_token(tampered) is None


def _alert_movement(client, headers, item_id, kind, qty, location_id=None, **extra):
    payload = {"item_id": item_id, "movement_type": kind, "quantity": str(qty), **extra}
    if location_id is not None:
        payload["location_id"] = location_id
    response = client.post("/api/v1/stock/movements", json=payload, headers=headers)
    assert response.status_code == 201, response.text


def test_alert_episode_dismissal_recovery_and_reappearance(client, seeded_env):
    e = seeded_env
    item_id, loc = e["item"]["id"], e["loc1"]["id"]
    for other_loc in (e["loc2"]["id"], e["loc3"]["id"]):
        assert client.put(f"/api/v1/locations/{other_loc}", json={"is_active": False}, headers=e["mgr_h"]).status_code == 200
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 15, loc)
    _alert_movement(client, e["mgr_h"], item_id, "issue", 1, loc)
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 1
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 2, loc)
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 0
    _alert_movement(client, e["mgr_h"], item_id, "issue", 1, loc)
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 1
    assert client.post(f"/api/v1/alerts/{item_id}/{loc}/dismiss", headers=e["mgr_h"]).status_code == 200
    assert client.post(f"/api/v1/alerts/{item_id}/{loc}/dismiss", headers=e["mgr_h"]).status_code == 200
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 0
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 1, loc)
    _alert_movement(client, e["mgr_h"], item_id, "issue", 2, loc)
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 1


def test_alert_location_authorization_and_count(client, seeded_env):
    e = seeded_env
    item_id, a, b = e["item"]["id"], e["loc1"]["id"], e["loc2"]["id"]
    assert client.put(f"/api/v1/locations/{e['loc3']['id']}", json={"is_active": False}, headers=e["mgr_h"]).status_code == 200
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 16, a)
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 20, b)
    _alert_movement(client, e["mgr_h"], item_id, "issue", 5, b)
    response = client.get("/api/v1/alerts", headers=e["mgr_h"]).json()
    assert [(row["location_id"], row["quantity"]) for row in response["alerts"]] == [(b, "15.00")]
    assert client.get("/api/v1/alerts/count", headers=e["staff_a_h"]).json() == {"count": 1}
    assert client.get("/api/v1/alerts/count", headers=e["staff_b_h"]).json() == {"count": 0}
    assert client.post(f"/api/v1/alerts/{item_id}/{b}/dismiss", headers=e["staff_b_h"]).status_code == 403
    assert client.post(f"/api/v1/alerts/{item_id}/{a}/dismiss", headers=e["staff_a_h"]).status_code == 409


def test_alert_transfer_adjustment_archive_and_inactive_location(client, seeded_env):
    e = seeded_env
    item_id, a, b = e["item"]["id"], e["loc1"]["id"], e["loc2"]["id"]
    assert client.put(f"/api/v1/locations/{e['loc3']['id']}", json={"is_active": False}, headers=e["mgr_h"]).status_code == 200
    _alert_movement(client, e["mgr_h"], item_id, "receipt", 20, a)
    _alert_movement(client, e["mgr_h"], item_id, "transfer", 10, source_location_id=a, destination_location_id=b)
    alerts = client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["alerts"]
    assert {row["location_id"] for row in alerts} == {a, b}
    _alert_movement(client, e["mgr_h"], item_id, "adjustment", 5, b, adjustment_direction="decrease", reason="Count correction")
    assert {row["location_id"] for row in client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["alerts"]} == {a, b}
    assert client.post(f"/api/v1/items/{item_id}/archive", headers=e["mgr_h"]).status_code == 200
    assert client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["count"] == 0
    assert client.post(f"/api/v1/items/{item_id}/restore", headers=e["mgr_h"]).status_code == 200
    assert client.put(f"/api/v1/locations/{b}", json={"is_active": False}, headers=e["mgr_h"]).status_code == 200
    assert all(row["location_id"] != b for row in client.get("/api/v1/alerts", headers=e["mgr_h"]).json()["alerts"])
    expired = create_access_token("42", expires_delta=timedelta(minutes=-5))
    assert decode_access_token(expired) is None


def test_oauth2_login_and_me_contract(client, seeded_env):
    # JSON body login must be rejected because OAuth2PasswordRequestForm expects form data
    bad_json = client.post(
        "/api/v1/auth/login",
        json={"username": "manager@example.com", "password": "ManagerPass123!"},
    )
    assert bad_json.status_code == 422

    me = client.get("/api/v1/auth/me", headers=seeded_env["mgr_h"])
    assert me.status_code == 200
    assert me.json()["email"] == "manager@example.com"
    assert me.json()["role"] == "manager"
    assert "hashed_password" not in me.json()

    # Wrong password
    wrong = client.post(
        "/api/v1/auth/login",
        data={"username": "manager@example.com", "password": "nope"},
    )
    assert wrong.status_code == 401


def test_admin_staff_creation_and_email_validation(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    staff_h = seeded_env["staff_a_h"]

    # Staff cannot create staff
    forbidden = client.post(
        "/api/v1/admin/staff",
        json={"email": "new@example.com", "password": "Password1", "full_name": "New"},
        headers=staff_h,
    )
    assert forbidden.status_code == 403

    # Invalid email rejected by EmailStr
    invalid_email = client.post(
        "/api/v1/admin/staff",
        json={"email": "not-an-email", "password": "Password1", "full_name": "Bad"},
        headers=mgr_h,
    )
    assert invalid_email.status_code == 422

    created = client.post(
        "/api/v1/admin/staff",
        json={"email": "NewStaff@Example.com", "password": "Password1", "full_name": "New Staff"},
        headers=mgr_h,
    )
    assert created.status_code == 201
    assert created.json()["email"] == "newstaff@example.com"

    # Duplicate returns 409
    dup = client.post(
        "/api/v1/admin/staff",
        json={"email": "newstaff@example.com", "password": "Password1", "full_name": "Dup"},
        headers=mgr_h,
    )
    assert dup.status_code == 409

    # Deactivate user blocks login & API
    uid = created.json()["id"]
    deact = client.patch(
        f"/api/v1/admin/users/{uid}",
        json={"is_active": False},
        headers=mgr_h,
    )
    assert deact.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            data={"username": "newstaff@example.com", "password": "Password1"},
        ).status_code
        == 403
    )


def test_items_search_filters_sorting_and_immutable_timeline(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    staff_a_h = seeded_env["staff_a_h"]
    item_id = seeded_env["item"]["id"]

    # Update item & check audit log
    upd = client.put(
        f"/api/v1/items/{item_id}",
        json={"name": "M8 Stainless Hex Bolt", "reorder_level": 25},
        headers=mgr_h,
    )
    assert upd.status_code == 200

    # Staff adds immutable note
    note_res = client.post(
        f"/api/v1/items/{item_id}/notes",
        json={"note": "Checked bin labels in WH-1"},
        headers=staff_a_h,
    )
    assert note_res.status_code == 201

    timeline = client.get(f"/api/v1/items/{item_id}/timeline", headers=staff_a_h)
    assert timeline.status_code == 200
    entries = timeline.json()
    assert len(entries) >= 4
    assert entries[0]["action"] == "created"
    assert any(
        e["field_name"] == "name" and e["old_value"] == "M8 Hex Bolt" and e["new_value"] == "M8 Stainless Hex Bolt"
        for e in entries
    )
    assert any(
        e["entry_type"] == "note" and e["note"] == "Checked bin labels in WH-1"
        for e in entries
    )

    # Stock receipts in loc1 (assigned to staff_a) and loc3 (unassigned to staff_a)
    client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 10, "location_id": seeded_env["loc1"]["id"]},
        headers=mgr_h,
    )
    client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 50, "location_id": seeded_env["loc3"]["id"]},
        headers=mgr_h,
    )

    # Staff A sees only 10.00 on hand; Manager sees 60.00
    mgr_items = client.get("/api/v1/items", params={"search": "BOLT"}, headers=mgr_h).json()
    assert mgr_items["total"] == 1
    assert Decimal(str(mgr_items["items"][0]["on_hand_quantity"])) == Decimal("60.00")

    staff_items = client.get("/api/v1/items", params={"search": "BOLT"}, headers=staff_a_h).json()
    assert Decimal(str(staff_items["items"][0]["on_hand_quantity"])) == Decimal("10.00")

    # Staff A filtering by unassigned loc3 -> 403
    forbidden_filter = client.get(
        "/api/v1/items",
        params={"location_id": seeded_env["loc3"]["id"]},
        headers=staff_a_h,
    )
    assert forbidden_filter.status_code == 403


def test_stock_movements_rules_idempotency_and_permissions(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    staff_a_h = seeded_env["staff_a_h"]
    staff_b_h = seeded_env["staff_b_h"]
    item_id = seeded_env["item"]["id"]
    loc1_id = seeded_env["loc1"]["id"]
    loc2_id = seeded_env["loc2"]["id"]
    loc3_id = seeded_env["loc3"]["id"]

    # 1. Receipt at loc1 by assigned staff_a
    r1 = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 50, "location_id": loc1_id},
        headers={**staff_a_h, "Idempotency-Key": "idem-receipt-1"},
    )
    assert r1.status_code == 201
    mov_id = r1.json()["id"]

    # Idempotent replay returns 200 with same ID and does not double stock
    r1_dup = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 50, "location_id": loc1_id},
        headers={**staff_a_h, "Idempotency-Key": "idem-receipt-1"},
    )
    assert r1_dup.status_code == 200
    assert r1_dup.json()["id"] == mov_id

    # Idempotency conflict returns 409
    r1_conflict = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 99, "location_id": loc1_id},
        headers={**staff_a_h, "Idempotency-Key": "idem-receipt-1"},
    )
    assert r1_conflict.status_code == 409

    # 2. Staff A cannot receive at loc3 (unassigned)
    unauth = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 10, "location_id": loc3_id},
        headers=staff_a_h,
    )
    assert unauth.status_code == 403

    # 3. Staff A can transfer loc1 -> loc2 (assigned to both), cannot transfer loc1 -> loc3
    t_unauth = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "transfer",
            "quantity": 10,
            "source_location_id": loc1_id,
            "destination_location_id": loc3_id,
        },
        headers=staff_a_h,
    )
    assert t_unauth.status_code == 403

    t_ok = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "transfer",
            "quantity": 20,
            "source_location_id": loc1_id,
            "destination_location_id": loc2_id,
        },
        headers=staff_a_h,
    )
    assert t_ok.status_code == 201

    # 4. Issue & negative stock rejection
    issue_bad = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "issue", "quantity": 35, "location_id": loc1_id},
        headers=staff_a_h,
    )
    assert issue_bad.status_code == 400

    issue_ok = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "issue", "quantity": 10, "location_id": loc1_id},
        headers=staff_a_h,
    )
    assert issue_ok.status_code == 201

    # 5. Adjustments: manager only, requires positive qty, direction, reason
    adj_staff = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "adjustment",
            "quantity": 5,
            "adjustment_direction": "increase",
            "location_id": loc1_id,
            "reason": "Found extra box",
        },
        headers=staff_a_h,
    )
    assert adj_staff.status_code == 403

    adj_no_reason = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "adjustment",
            "quantity": 5,
            "adjustment_direction": "increase",
            "location_id": loc1_id,
        },
        headers=mgr_h,
    )
    assert adj_no_reason.status_code == 422

    adj_neg_qty = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "adjustment",
            "quantity": -5,
            "adjustment_direction": "decrease",
            "location_id": loc1_id,
            "reason": "Negative quantity prohibited",
        },
        headers=mgr_h,
    )
    assert adj_neg_qty.status_code == 422

    adj_dec_too_much = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "adjustment",
            "quantity": 500,
            "adjustment_direction": "decrease",
            "location_id": loc1_id,
            "reason": "Damaged",
        },
        headers=mgr_h,
    )
    assert adj_dec_too_much.status_code == 400

    adj_ok = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "adjustment",
            "quantity": 5,
            "adjustment_direction": "decrease",
            "location_id": loc1_id,
            "reason": "Damaged in transit",
        },
        headers=mgr_h,
    )
    assert adj_ok.status_code == 201

    # Check final derived balances: loc1 = 50 - 20 - 10 - 5 = 15, loc2 = 20
    stock_detail = client.get(f"/api/v1/stock/items/{item_id}", headers=staff_a_h).json()
    assert Decimal(str(stock_detail["total_quantity"])) == Decimal("35.00")
    loc_map = {e["location_id"]: Decimal(str(e["quantity"])) for e in stock_detail["locations"]}
    assert loc_map[loc1_id] == Decimal("15.00")
    assert loc_map[loc2_id] == Decimal("20.00")
    assert loc3_id not in loc_map

    # Staff B has no access to loc1/loc2 movements or stock
    assert client.get(f"/api/v1/stock/movements/{mov_id}", headers=staff_b_h).status_code == 403
    assert client.get(f"/api/v1/stock/locations/{loc1_id}", headers=staff_b_h).status_code == 403
    assert client.get(f"/api/v1/stock/items/{item_id}", headers=staff_b_h).json()["total_quantity"] == "0.00"

    # Ledger immutability: no PUT/PATCH/DELETE allowed
    assert client.delete(f"/api/v1/stock/movements/{mov_id}", headers=mgr_h).status_code == 405
    assert client.put(f"/api/v1/stock/movements/{mov_id}", json={}, headers=mgr_h).status_code == 405

    # Archived item blocks new movements
    assert client.post(f"/api/v1/items/{item_id}/archive", headers=mgr_h).status_code == 200
    archived_mov = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 5, "location_id": loc1_id},
        headers=mgr_h,
    )
    assert archived_mov.status_code == 400


def test_categories_locations_and_inactive_location_blocking(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    staff_a_h = seeded_env["staff_a_h"]
    loc1_id = seeded_env["loc1"]["id"]
    loc3_id = seeded_env["loc3"]["id"]
    item_id = seeded_env["item"]["id"]

    # Duplicate category -> 409; staff create category -> 403
    assert (
        client.post("/api/v1/categories", json={"name": "Fasteners"}, headers=mgr_h).status_code
        == 409
    )
    assert (
        client.post("/api/v1/categories", json={"name": "Tools"}, headers=staff_a_h).status_code
        == 403
    )

    # Category with items cannot be deleted; empty category can be created, updated, deleted
    assert (
        client.delete(f"/api/v1/categories/{seeded_env['cat_id']}", headers=mgr_h).status_code
        == 400
    )
    empty_cat = client.post("/api/v1/categories", json={"name": "TempCat"}, headers=mgr_h)
    assert empty_cat.status_code == 201
    cid = empty_cat.json()["id"]
    assert client.put(f"/api/v1/categories/{cid}", json={"name": "TempCat2"}, headers=mgr_h).status_code == 200
    assert client.delete(f"/api/v1/categories/{cid}", headers=mgr_h).status_code == 204

    # Staff list_locations sees only assigned locations (loc1, loc2), not loc3
    staff_locs = client.get("/api/v1/locations", headers=staff_a_h).json()
    assert {l["id"] for l in staff_locs} == {loc1_id, seeded_env["loc2"]["id"]}
    assert client.get(f"/api/v1/locations/{loc3_id}", headers=staff_a_h).status_code == 403

    # Duplicate location code -> 409
    assert (
        client.post("/api/v1/locations", json={"name": "Other", "code": "WH-1"}, headers=mgr_h).status_code
        == 409
    )

    # Deactivating a location blocks new movements there
    assert (
        client.put(f"/api/v1/locations/{loc1_id}", json={"is_active": False}, headers=mgr_h).status_code
        == 200
    )
    blocked = client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 5, "location_id": loc1_id},
        headers=mgr_h,
    )
    assert blocked.status_code == 400


def test_item_pagination_below_reorder_sort_restore_and_delete_guard(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    cat_id = seeded_env["cat_id"]
    loc1_id = seeded_env["loc1"]["id"]
    item1_id = seeded_env["item"]["id"]  # reorder_level=15

    item2 = client.post(
        "/api/v1/items",
        json={
            "sku": "NUT-M8",
            "name": "M8 Hex Nut",
            "unit_of_measure": "pcs",
            "reorder_level": 10,
            "category_id": cat_id,
        },
        headers=mgr_h,
    ).json()

    # Receive 30 for item1 (above reorder 15) and 5 for item2 (below reorder 10)
    assert client.post(
        "/api/v1/stock/movements",
        json={"item_id": item1_id, "movement_type": "receipt", "quantity": 30, "location_id": loc1_id},
        headers=mgr_h,
    ).status_code == 201
    assert client.post(
        "/api/v1/stock/movements",
        json={"item_id": item2["id"], "movement_type": "receipt", "quantity": 5, "location_id": loc1_id},
        headers=mgr_h,
    ).status_code == 201

    # below_reorder filter
    low = client.get("/api/v1/items", params={"below_reorder": True}, headers=mgr_h).json()
    assert low["total"] == 1
    assert low["items"][0]["id"] == item2["id"]

    # Sort by on_hand ascending + pagination
    page1 = client.get(
        "/api/v1/items",
        params={"sort": "on_hand", "page": 1, "page_size": 1},
        headers=mgr_h,
    ).json()
    assert page1["total"] == 2
    assert page1["items"][0]["id"] == item2["id"]

    # Archive -> Restore -> Delete blocked by movement history
    assert client.post(f"/api/v1/items/{item1_id}/archive", headers=mgr_h).json()["is_archived"] is True
    assert client.post(f"/api/v1/items/{item1_id}/restore", headers=mgr_h).json()["is_archived"] is False
    assert client.delete(f"/api/v1/items/{item1_id}", headers=mgr_h).status_code == 400


def test_staff_partial_transfer_and_summary_isolation(client, seeded_env):
    mgr_h = seeded_env["mgr_h"]
    staff_a_h = seeded_env["staff_a_h"]
    staff_b_h = seeded_env["staff_b_h"]
    item_id = seeded_env["item"]["id"]
    loc1_id = seeded_env["loc1"]["id"]
    loc2_id = seeded_env["loc2"]["id"]
    loc3_id = seeded_env["loc3"]["id"]

    # Seed loc1=10 (staff_a), loc3=40 (staff_b)
    assert client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 10, "location_id": loc1_id},
        headers=mgr_h,
    ).status_code == 201
    assert client.post(
        "/api/v1/stock/movements",
        json={"item_id": item_id, "movement_type": "receipt", "quantity": 40, "location_id": loc3_id},
        headers=mgr_h,
    ).status_code == 201

    # Staff B (assigned only to loc3) cannot transfer loc3 -> loc1 OR loc1 -> loc3
    assert client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "transfer",
            "quantity": 5,
            "source_location_id": loc3_id,
            "destination_location_id": loc1_id,
        },
        headers=staff_b_h,
    ).status_code == 403
    assert client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "transfer",
            "quantity": 5,
            "source_location_id": loc1_id,
            "destination_location_id": loc3_id,
        },
        headers=staff_b_h,
    ).status_code == 403

    # Failed transfer due to insufficient stock leaves balances unchanged
    failed_t = client.post(
        "/api/v1/stock/movements",
        json={
            "item_id": item_id,
            "movement_type": "transfer",
            "quantity": 99,
            "source_location_id": loc1_id,
            "destination_location_id": loc2_id,
        },
        headers=staff_a_h,
    )
    assert failed_t.status_code == 400
    assert Decimal(client.get(f"/api/v1/stock/items/{item_id}", headers=staff_a_h).json()["total_quantity"]) == Decimal("10.00")

    # Summary & movement list isolation
    staff_a_sum = client.get("/api/v1/stock/summary", headers=staff_a_h).json()["positions"]
    assert {r["location_id"] for r in staff_a_sum} == {loc1_id}
    assert client.get("/api/v1/stock/movements", params={"location_id": loc3_id}, headers=staff_a_h).status_code == 403
    staff_a_movs = client.get("/api/v1/stock/movements", headers=staff_a_h).json()
    assert staff_a_movs["total"] == 1
