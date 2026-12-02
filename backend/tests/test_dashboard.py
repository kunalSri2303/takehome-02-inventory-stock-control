from datetime import datetime, timedelta, timezone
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
from app.models.category import Category
from app.models.item import Item
from app.models.location import Location
from app.models.staff_assignment import StaffLocationAssignment
from app.models.stock_movement import AdjustmentDirection, MovementType, StockMovement
from app.models.user import User, UserRole
from app.services.dashboard import get_dashboard_overview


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


def _login_headers(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_dashboard_requires_auth_and_validates_query_params(client, db_session):
    assert client.get("/api/v1/dashboard").status_code == 401
    assert client.get("/api/v1/dashboard/recent-movements").status_code == 401

    mgr = User(
        email="mgr@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Manager",
        role=UserRole.MANAGER,
        is_active=True,
    )
    db_session.add(mgr)
    db_session.commit()
    h = _login_headers(client, "mgr@example.com", "Pass123!")

    assert client.get("/api/v1/dashboard", params={"recent_limit": 0}, headers=h).status_code == 422
    assert client.get("/api/v1/dashboard/recent-movements", params={"sort_by": "bad"}, headers=h).status_code == 400
    assert client.get("/api/v1/dashboard/recent-movements", params={"sort_order": "bad"}, headers=h).status_code == 400
    assert client.get("/api/v1/dashboard/recent-movements", params={"page": 0}, headers=h).status_code == 422


def test_dashboard_empty_database_and_zero_activity(client, db_session):
    mgr = User(
        email="mgr@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Manager",
        role=UserRole.MANAGER,
        is_active=True,
    )
    db_session.add(mgr)
    db_session.commit()
    h = _login_headers(client, "mgr@example.com", "Pass123!")

    res = client.get("/api/v1/dashboard", headers=h)
    assert res.status_code == 200
    data = res.json()

    assert data["kpis"] == {
        "total_active_items": 0,
        "total_active_locations": 0,
        "total_stock_quantity": "0.00",
        "items_below_reorder": 0,
        "active_alert_count": 0,
        "total_stock_movements": 0,
        "movements_today": 0,
        "movements_last_7_days": 0,
    }
    assert data["categories"] == []
    assert data["locations"] == []
    assert len(data["weekly_activity"]) == 8
    for week in data["weekly_activity"]:
        assert week["receipt_quantity"] == "0.00"
        assert week["issue_quantity"] == "0.00"
        assert week["transfer_quantity"] == "0.00"
        assert week["adjustment_quantity"] == "0.00"
        assert week["movement_count"] == 0
    assert data["recent_movements"] == []


def test_dashboard_kpis_categories_locations_and_staff_isolation(client, db_session):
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
    unassigned_staff = User(
        email="nobody@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="No Locations",
        role=UserRole.STAFF,
        is_active=True,
    )
    db_session.add_all([mgr, staff, unassigned_staff])
    db_session.flush()

    cat_elec = Category(name="Electronics")
    cat_empty = Category(name="EmptyCat")
    db_session.add_all([cat_elec, cat_empty])
    db_session.flush()

    loc_main = Location(name="Main Warehouse", code="WH-1", is_active=True)
    loc_vault = Location(name="Vault", code="V-1", is_active=True)
    loc_inactive = Location(name="Old Shed", code="OLD-1", is_active=False)
    db_session.add_all([loc_main, loc_vault, loc_inactive])
    db_session.flush()

    db_session.add(
        StaffLocationAssignment(
            user_id=staff.id, location_id=loc_main.id, assigned_by_id=mgr.id
        )
    )

    # Item 1: reorder=20. In loc_main=15 (low at loc_main), in loc_vault=50 (total=65 -> NOT low for manager, IS low for staff!)
    item1 = Item(
        sku="SKU-1",
        name="Router",
        unit_of_measure="pcs",
        reorder_level=Decimal("20.00"),
        category_id=cat_elec.id,
        is_archived=False,
    )
    # Item 2: reorder=10, stock=10 at loc_main (at reorder -> low)
    item2 = Item(
        sku="SKU-2",
        name="Switch",
        unit_of_measure="pcs",
        reorder_level=Decimal("10.00"),
        category_id=cat_elec.id,
        is_archived=False,
    )
    # Item 3: archived (excluded from active item & low-stock counts)
    item3 = Item(
        sku="SKU-3",
        name="Legacy Modem",
        unit_of_measure="pcs",
        reorder_level=Decimal("5.00"),
        category_id=cat_elec.id,
        is_archived=True,
    )
    db_session.add_all([item1, item2, item3])
    db_session.flush()

    now = datetime.now(timezone.utc)
    db_session.add_all(
        [
            StockMovement(
                item_id=item1.id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("15.00"),
                location_id=loc_main.id,
                user_id=mgr.id,
                created_at=now,
            ),
            StockMovement(
                item_id=item1.id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("50.00"),
                location_id=loc_vault.id,
                user_id=mgr.id,
                created_at=now - timedelta(days=3),
            ),
            StockMovement(
                item_id=item2.id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("10.00"),
                location_id=loc_main.id,
                user_id=staff.id,
                created_at=now - timedelta(days=10),
            ),
        ]
    )
    db_session.commit()

    mgr_h = _login_headers(client, "mgr@example.com", "Pass123!")
    staff_h = _login_headers(client, "staff@example.com", "Pass123!")
    nobody_h = _login_headers(client, "nobody@example.com", "Pass123!")

    # Manager view
    mgr_dash = client.get("/api/v1/dashboard", headers=mgr_h).json()
    assert mgr_dash["kpis"] == {
        "total_active_items": 2,
        "total_active_locations": 2,
        "total_stock_quantity": "75.00",
        "items_below_reorder": 1,  # item2 (10 <= 10); item1 is 65 > 20
        "active_alert_count": 3,
        "total_stock_movements": 3,
        "movements_today": 1,
        "movements_last_7_days": 2,
    }
    cat_map = {c["category_name"]: c for c in mgr_dash["categories"]}
    assert cat_map["Electronics"]["item_count"] == 2
    assert cat_map["Electronics"]["total_quantity"] == "75.00"
    assert cat_map["EmptyCat"]["item_count"] == 0
    assert cat_map["EmptyCat"]["total_quantity"] == "0.00"

    loc_map = {l["location_code"]: l for l in mgr_dash["locations"]}
    assert set(loc_map.keys()) == {"WH-1", "V-1", "OLD-1"}
    assert loc_map["WH-1"]["total_quantity"] == "25.00"
    assert loc_map["WH-1"]["low_stock_items_count"] == 2  # 15<=20 and 10<=10
    assert loc_map["V-1"]["total_quantity"] == "50.00"
    assert loc_map["V-1"]["low_stock_items_count"] == 0
    assert len(mgr_dash["recent_movements"]) == 3

    # Staff view (isolated to WH-1 only; Vault must NOT leak)
    staff_dash = client.get("/api/v1/dashboard", headers=staff_h).json()
    assert staff_dash["kpis"] == {
        "total_active_items": 2,
        "total_active_locations": 1,
        "total_stock_quantity": "25.00",
        "items_below_reorder": 2,  # item1=15<=20 and item2=10<=10 within WH-1
        "active_alert_count": 2,
        "total_stock_movements": 2,
        "movements_today": 1,
        "movements_last_7_days": 1,
    }
    staff_cat = {c["category_name"]: c for c in staff_dash["categories"]}
    assert staff_cat["Electronics"]["total_quantity"] == "25.00"
    assert [l["location_code"] for l in staff_dash["locations"]] == ["WH-1"]
    assert len(staff_dash["recent_movements"]) == 2
    assert all(m["location_id"] == loc_main.id for m in staff_dash["recent_movements"])

    # Unassigned staff sees zero stock and zero locations/movements
    nobody_dash = client.get("/api/v1/dashboard", headers=nobody_h).json()
    assert nobody_dash["kpis"]["total_active_locations"] == 0
    assert nobody_dash["kpis"]["total_stock_quantity"] == "0.00"
    assert nobody_dash["kpis"]["total_stock_movements"] == 0
    assert nobody_dash["locations"] == []
    assert nobody_dash["recent_movements"] == []


def test_dashboard_eight_week_date_grouping_and_recent_sorting(client, db_session):
    mgr = User(
        email="mgr@example.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Alice Manager",
        role=UserRole.MANAGER,
        is_active=True,
    )
    cat = Category(name="Cables")
    loc_a = Location(name="Loc A", code="A")
    loc_b = Location(name="Loc B", code="B")
    db_session.add_all([mgr, cat, loc_a, loc_b])
    db_session.flush()

    item = Item(
        sku="CBL-1",
        name="Cat6 Cable",
        unit_of_measure="m",
        reorder_level=Decimal("5.00"),
        category_id=cat.id,
    )
    db_session.add(item)
    db_session.flush()

    # Fixed reference Wednesday 2026-12-02 12:00 UTC -> current week starts Monday 2026-11-30
    ref_now = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
    # 7 weeks ago Monday = 2026-10-12
    oldest_in_window = datetime(2026, 10, 13, 9, 0, 0, tzinfo=timezone.utc)
    two_weeks_ago = datetime(2026, 11, 17, 10, 0, 0, tzinfo=timezone.utc)
    outside_window = datetime(2026, 10, 11, 23, 59, 0, tzinfo=timezone.utc)

    db_session.add_all(
        [
            # Outside 8-week window (should be excluded from weekly_activity)
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("100.00"),
                location_id=loc_a.id,
                user_id=mgr.id,
                created_at=outside_window,
            ),
            # Week 0 (oldest in window: 2026-10-12)
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("40.00"),
                location_id=loc_a.id,
                user_id=mgr.id,
                created_at=oldest_in_window,
            ),
            # Week 5 (2026-11-16): issue + transfer
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.ISSUE,
                quantity=Decimal("10.00"),
                location_id=loc_a.id,
                user_id=mgr.id,
                created_at=two_weeks_ago,
            ),
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.TRANSFER,
                quantity=Decimal("20.00"),
                source_location_id=loc_a.id,
                destination_location_id=loc_b.id,
                user_id=mgr.id,
                created_at=two_weeks_ago + timedelta(hours=2),
            ),
            # Week 7 (current week 2026-11-30): adjustment increase & decrease
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.ADJUSTMENT,
                quantity=Decimal("5.00"),
                adjustment_direction=AdjustmentDirection.INCREASE,
                location_id=loc_a.id,
                reason="Cycle count +",
                user_id=mgr.id,
                created_at=ref_now - timedelta(hours=3),
            ),
            StockMovement(
                item_id=item.id,
                movement_type=MovementType.ADJUSTMENT,
                quantity=Decimal("3.00"),
                adjustment_direction=AdjustmentDirection.DECREASE,
                location_id=loc_a.id,
                reason="Cycle count -",
                user_id=mgr.id,
                created_at=ref_now - timedelta(hours=1),
            ),
        ]
    )
    db_session.commit()

    overview = get_dashboard_overview(db_session, mgr, reference_now=ref_now)
    assert overview.kpis.total_stock_movements == 6
    assert len(overview.weekly_activity) == 8

    # Week 0 = 2026-10-12
    w0 = overview.weekly_activity[0]
    assert str(w0.week_start) == "2026-10-12"
    assert w0.receipt_quantity == Decimal("40.00")
    assert w0.movement_count == 1

    # Week 1..4 = empty zero-activity weeks
    for idx in (1, 2, 3, 4, 6):
        assert overview.weekly_activity[idx].movement_count == 0
        assert overview.weekly_activity[idx].receipt_quantity == Decimal("0.00")

    # Week 5 = 2026-11-16
    w5 = overview.weekly_activity[5]
    assert str(w5.week_start) == "2026-11-16"
    assert w5.issue_quantity == Decimal("10.00")
    assert w5.transfer_quantity == Decimal("20.00")
    assert w5.movement_count == 2

    # Week 7 = 2026-11-30
    w7 = overview.weekly_activity[7]
    assert str(w7.week_start) == "2026-11-30"
    assert w7.adjustment_increase_quantity == Decimal("5.00")
    assert w7.adjustment_decrease_quantity == Decimal("3.00")
    assert w7.adjustment_quantity == Decimal("8.00")
    assert w7.movement_count == 2

    # Recent movements endpoint sorting & pagination
    mgr_h = _login_headers(client, "mgr@example.com", "Pass123!")
    sorted_res = client.get(
        "/api/v1/dashboard/recent-movements",
        params={"sort_by": "quantity", "sort_order": "asc", "page": 1, "page_size": 2},
        headers=mgr_h,
    ).json()
    assert sorted_res["total"] == 6
    assert len(sorted_res["items"]) == 2
    assert Decimal(sorted_res["items"][0]["quantity"]) == Decimal("3.00")
    assert Decimal(sorted_res["items"][1]["quantity"]) == Decimal("5.00")
