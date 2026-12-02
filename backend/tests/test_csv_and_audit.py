import csv
import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import get_password_hash
from app.core.database import Base
from app.dependencies.db import get_db
from app.main import app
from app.models.audit_log import ItemAuditLog
from app.models.category import Category
from app.models.item import Item
from app.models.item_note import ItemNote
from app.models.location import Location
from app.models.staff_assignment import StaffLocationAssignment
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


def _auth(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture()
def env(db_session, client):
    mgr = User(
        email="mgr@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Alice Manager",
        role=UserRole.MANAGER,
        is_active=True,
    )
    staff = User(
        email="staff@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Bob Staff",
        role=UserRole.STAFF,
        is_active=True,
    )
    db_session.add_all([mgr, staff])
    db_session.flush()

    cat = Category(name="Hardware")
    loc_a = Location(name="Main Warehouse", code="WH-A")
    loc_b = Location(name="Restricted Vault", code="VAULT-B")
    db_session.add_all([cat, loc_a, loc_b])
    db_session.flush()

    db_session.add(
        StaffLocationAssignment(
            user_id=staff.id, location_id=loc_a.id, assigned_by_id=mgr.id
        )
    )
    existing_item = Item(
        sku="EXIST-1",
        name="Existing Bolt",
        unit_of_measure="pcs",
        reorder_level=Decimal("10.00"),
        category_id=cat.id,
    )
    archived_item = Item(
        sku="ARCH-1",
        name="Archived Part",
        unit_of_measure="pcs",
        reorder_level=Decimal("5.00"),
        category_id=cat.id,
        is_archived=True,
    )
    db_session.add_all([existing_item, archived_item])
    db_session.commit()

    return {
        "mgr_h": _auth(client, "mgr@example.com", "Pass123!"),
        "staff_h": _auth(client, "staff@example.com", "Pass123!"),
        "cat": cat,
        "loc_a": loc_a,
        "loc_b": loc_b,
        "existing_item": existing_item,
        "archived_item": archived_item,
    }


def _csv_file(content: str, filename: str = "upload.csv"):
    return {"file": (filename, io.BytesIO(content.encode("utf-8")), "text/csv")}


def test_item_csv_import_mixed_rows_and_permissions(client, env):
    # Staff cannot import items
    assert (
        client.post(
            "/api/v1/items/import",
            files=_csv_file("sku,name,category\nA,Item A,Hardware\n"),
            headers=env["staff_h"],
        ).status_code
        == 403
    )

    # Missing required header -> 400
    assert (
        client.post(
            "/api/v1/items/import",
            files=_csv_file("sku,name\nA,Item A\n"),
            headers=env["mgr_h"],
        ).status_code
        == 400
    )

    csv_payload = (
        "sku,name,category,unit_of_measure,reorder_level,description\n"
        "NEW-1,Steel Washer,Hardware,pcs,25,M8 washer\n"
        "EXIST-1,Duplicate In DB,Hardware,pcs,5,\n"
        "NEW-1,Duplicate In Same CSV,Hardware,pcs,5,\n"
        "BAD-CAT,Mystery Item,NoSuchCategory,pcs,5,\n"
        "NEG-RL,Negative Reorder,Hardware,pcs,-2,\n"
        "NEW-2,Copper Nut,hardware,boxes,12.5,Case-insensitive category\n"
    )
    res = client.post(
        "/api/v1/items/import",
        files=_csv_file(csv_payload),
        headers=env["mgr_h"],
    )
    assert res.status_code == 200, res.text
    report = res.json()
    assert report["total_rows"] == 6
    assert report["imported_count"] == 2
    assert report["failed_count"] == 4

    by_row = {r["row_number"]: r for r in report["results"]}
    assert by_row[2]["status"] == "imported"
    assert by_row[3]["status"] == "error"
    assert by_row[4]["status"] == "error"
    assert by_row[5]["status"] == "error"
    assert by_row[6]["status"] == "error"
    assert by_row[7]["status"] == "imported"

    # Imported items have audit log 'created' entry in timeline
    tl = client.get(
        f"/api/v1/items/{by_row[2]['record_id']}/timeline", headers=env["mgr_h"]
    )
    assert tl.status_code == 200
    assert tl.json()[0]["action"] == "created"
    assert "CSV import" in tl.json()[0]["new_value"]


def test_receipt_csv_import_ledger_idempotency_and_staff_isolation(client, env):
    # Staff imports 3 rows: 1 valid at assigned WH-A, 1 unauthorized at VAULT-B, 1 invalid qty
    staff_csv = (
        "sku,location_code,quantity,reason,idempotency_key\n"
        "EXIST-1,WH-A,30,PO-1,csv-idem-1\n"
        "EXIST-1,VAULT-B,20,Unauthorized loc,csv-idem-2\n"
        "EXIST-1,WH-A,-5,Negative qty,csv-idem-3\n"
    )
    res = client.post(
        "/api/v1/stock/import-receipts",
        files=_csv_file(staff_csv),
        headers=env["staff_h"],
    )
    assert res.status_code == 200, res.text
    rep = res.json()
    assert rep["total_rows"] == 3
    assert rep["imported_count"] == 1
    assert rep["failed_count"] == 2
    assert "Not authorized" in rep["results"][1]["error"]

    # Replay same idempotency key with same payload -> replayed, no double stock;
    # reuse same key with different quantity -> error (409 conflict);
    # archived item -> error
    mgr_csv = (
        "sku,location_code,quantity,reason,idempotency_key\n"
        "EXIST-1,WH-A,30,PO-1,csv-idem-1\n"
        "EXIST-1,WH-A,99,Tampered,csv-idem-1\n"
        "ARCH-1,WH-A,10,Archived item,\n"
        "EXIST-1,VAULT-B,50,Manager reserve,\n"
    )
    res2 = client.post(
        "/api/v1/stock/import-receipts",
        files=_csv_file(mgr_csv),
        headers=env["mgr_h"],
    )
    assert res2.status_code == 200
    rep2 = res2.json()
    assert rep2["imported_count"] == 1
    assert rep2["replayed_count"] == 1
    assert rep2["failed_count"] == 2

    # Verify ledger balances: WH-A = 30.00 (not 60.00), VAULT-B = 50.00
    stock_detail = client.get(
        f"/api/v1/stock/items/{env['existing_item'].id}", headers=env["mgr_h"]
    ).json()
    assert Decimal(stock_detail["total_quantity"]) == Decimal("80.00")


def test_stock_csv_export_accuracy_and_staff_isolation(client, env):
    # Record receipt & transfer
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={
                "item_id": env["existing_item"].id,
                "movement_type": "receipt",
                "quantity": 45,
                "location_id": env["loc_a"].id,
            },
            headers=env["mgr_h"],
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={
                "item_id": env["existing_item"].id,
                "movement_type": "receipt",
                "quantity": 60,
                "location_id": env["loc_b"].id,
            },
            headers=env["mgr_h"],
        ).status_code
        == 201
    )

    # Manager export contains both WH-A (45.00) and VAULT-B (60.00)
    mgr_exp = client.get("/api/v1/stock/export", headers=env["mgr_h"])
    assert mgr_exp.status_code == 200
    assert "text/csv" in mgr_exp.headers["content-type"]
    assert "stock-positions.csv" in mgr_exp.headers["content-disposition"]

    mgr_rows = list(csv.DictReader(io.StringIO(mgr_exp.text)))
    by_loc = {r["location_code"]: r for r in mgr_rows}
    assert by_loc["WH-A"]["quantity_on_hand"] == "45.00"
    assert by_loc["VAULT-B"]["quantity_on_hand"] == "60.00"
    assert by_loc["WH-A"]["category"] == "Hardware"

    # Staff export contains ONLY WH-A (never VAULT-B)
    staff_exp = client.get("/api/v1/stock/export", headers=env["staff_h"])
    assert staff_exp.status_code == 200
    staff_rows = list(csv.DictReader(io.StringIO(staff_exp.text)))
    assert [r["location_code"] for r in staff_rows] == ["WH-A"]
    assert staff_rows[0]["quantity_on_hand"] == "45.00"

    # Staff passing unassigned location_id -> 403
    assert (
        client.get(
            "/api/v1/stock/export",
            params={"location_id": env["loc_b"].id},
            headers=env["staff_h"],
        ).status_code
        == 403
    )


def test_audit_log_and_note_immutability(client, db_session, env):
    item_id = env["existing_item"].id

    # Unauthenticated cannot access timeline or add notes
    assert client.get(f"/api/v1/items/{item_id}/timeline").status_code == 401
    assert (
        client.post(f"/api/v1/items/{item_id}/notes", json={"note": "x"}).status_code
        == 401
    )

    # Create audit & note via API
    assert (
        client.put(
            f"/api/v1/items/{item_id}",
            json={"name": "Existing Bolt v2", "reorder_level": 20},
            headers=env["mgr_h"],
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/items/{item_id}/notes",
            json={"note": "Permanent inspection note"},
            headers=env["staff_h"],
        ).status_code
        == 201
    )

    # API exposes no edit/delete endpoints for timeline or notes
    assert (
        client.delete(f"/api/v1/items/{item_id}/timeline", headers=env["mgr_h"]).status_code
        == 405
    )
    assert (
        client.delete(f"/api/v1/items/{item_id}/notes", headers=env["mgr_h"]).status_code
        == 405
    )

    # ORM immutability listeners block updates and deletes even by application code
    audit_row = db_session.query(ItemAuditLog).filter(ItemAuditLog.item_id == item_id).first()
    assert audit_row is not None
    audit_row.new_value = "tampered"
    with pytest.raises(ValueError, match="immutable"):
        db_session.commit()
    db_session.rollback()

    db_session.delete(audit_row)
    with pytest.raises(ValueError, match="immutable"):
        db_session.commit()
    db_session.rollback()

    note_row = db_session.query(ItemNote).filter(ItemNote.item_id == item_id).first()
    assert note_row is not None
    note_row.note = "tampered"
    with pytest.raises(ValueError, match="immutable"):
        db_session.commit()
    db_session.rollback()

    db_session.delete(note_row)
    with pytest.raises(ValueError, match="immutable"):
        db_session.commit()
    db_session.rollback()
