from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.auth.security import get_password_hash
from app.core.config import settings
from app.dependencies.db import get_db
from app.main import app
from app.models.category import Category
from app.models.alert_dismissal import AlertDismissal
from app.models.item import Item
from app.models.location import Location
from app.models.stock_movement import AdjustmentDirection, MovementType, StockMovement
from app.models.user import User, UserRole
from app.services.stock import get_location_stock

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def pg_engine():
    base_url = make_url(settings.DATABASE_URL)
    test_db_name = f"{base_url.database}_test"
    admin_url = base_url.set(database="postgres")
    test_url = base_url.set(database=test_db_name)

    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": test_db_name},
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{test_db_name}"'))
    admin_engine.dispose()

    # Run Alembic migrations against the dedicated PostgreSQL test database
    alembic_cfg = Config("alembic.ini")
    # Pass via environment override so alembic/env.py picks up test_url
    import os

    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
    try:
        # Refresh settings DATABASE_URL_RAW for alembic env.py
        settings.DATABASE_URL_RAW = os.environ["DATABASE_URL"]
        command.upgrade(alembic_cfg, "head")
    finally:
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        settings.DATABASE_URL_RAW = base_url.render_as_string(hide_password=False)

    engine = create_engine(test_url, pool_size=20, max_overflow=20, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def pg_session_factory(pg_engine):
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE stock_movements, item_audit_logs, item_notes, "
                "alert_dismissals, staff_location_assignments, items, categories, "
                "locations, users RESTART IDENTITY CASCADE"
            )
        )
    return SessionFactory


@pytest.fixture()
def pg_seeded(pg_session_factory):
    db = pg_session_factory()
    try:
        mgr = User(
            email="pgmgr@example.com",
            hashed_password=get_password_hash("PgPass123!"),
            full_name="PG Manager",
            role=UserRole.MANAGER,
            is_active=True,
        )
        cat = Category(name="Hardware")
        loc_a = Location(name="Warehouse A", code="PG-A")
        loc_b = Location(name="Warehouse B", code="PG-B")
        db.add_all([mgr, cat, loc_a, loc_b])
        db.flush()

        item = Item(
            sku="PG-ITEM-1",
            name="PG Widget",
            unit_of_measure="units",
            reorder_level=Decimal("10.00"),
            category_id=cat.id,
        )
        db.add(item)
        db.commit()
        for obj in (mgr, cat, loc_a, loc_b, item):
            db.refresh(obj)
        return {
            "manager_id": mgr.id,
            "manager_email": mgr.email,
            "loc_a_id": loc_a.id,
            "loc_b_id": loc_b.id,
            "item_id": item.id,
        }
    finally:
        db.close()


def _override_pg_db(SessionFactory):
    def _dep():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    return _dep


def test_postgres_database_check_and_restrict_constraints(pg_session_factory, pg_seeded):
    db = pg_session_factory()
    try:
        item_id = pg_seeded["item_id"]
        loc_a_id = pg_seeded["loc_a_id"]
        loc_b_id = pg_seeded["loc_b_id"]
        user_id = pg_seeded["manager_id"]

        # Valid movements of all 4 types can coexist with null idempotency_key
        m1 = StockMovement(
            item_id=item_id,
            movement_type=MovementType.RECEIPT,
            quantity=Decimal("50.00"),
            location_id=loc_a_id,
            user_id=user_id,
        )
        m2 = StockMovement(
            item_id=item_id,
            movement_type=MovementType.ISSUE,
            quantity=Decimal("10.00"),
            location_id=loc_a_id,
            user_id=user_id,
        )
        m3 = StockMovement(
            item_id=item_id,
            movement_type=MovementType.TRANSFER,
            quantity=Decimal("15.00"),
            source_location_id=loc_a_id,
            destination_location_id=loc_b_id,
            user_id=user_id,
        )
        m4 = StockMovement(
            item_id=item_id,
            movement_type=MovementType.ADJUSTMENT,
            quantity=Decimal("5.00"),
            adjustment_direction=AdjustmentDirection.DECREASE,
            location_id=loc_a_id,
            reason="Damaged",
            user_id=user_id,
        )
        db.add_all([m1, m2, m3, m4])
        db.commit()

        # Negative/zero quantity rejected
        for bad_qty in (Decimal("0.00"), Decimal("-5.00")):
            db.add(
                StockMovement(
                    item_id=item_id,
                    movement_type=MovementType.ADJUSTMENT,
                    quantity=bad_qty,
                    adjustment_direction=AdjustmentDirection.DECREASE,
                    location_id=loc_a_id,
                    reason="Bad qty",
                    user_id=user_id,
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

        # Adjustment without direction rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.ADJUSTMENT,
                quantity=Decimal("5.00"),
                adjustment_direction=None,
                location_id=loc_a_id,
                reason="Missing direction",
                user_id=user_id,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Non-adjustment with direction rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("5.00"),
                adjustment_direction=AdjustmentDirection.INCREASE,
                location_id=loc_a_id,
                user_id=user_id,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Adjustment without reason rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.ADJUSTMENT,
                quantity=Decimal("5.00"),
                adjustment_direction=AdjustmentDirection.INCREASE,
                location_id=loc_a_id,
                reason="   ",
                user_id=user_id,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Transfer with same source/dest rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.TRANSFER,
                quantity=Decimal("5.00"),
                source_location_id=loc_a_id,
                destination_location_id=loc_a_id,
                user_id=user_id,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Non-transfer with missing location_id rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("5.00"),
                location_id=None,
                user_id=user_id,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Duplicate non-null idempotency_key rejected
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("1.00"),
                location_id=loc_a_id,
                user_id=user_id,
                idempotency_key="unique-key-test",
            )
        )
        db.commit()
        db.add(
            StockMovement(
                item_id=item_id,
                movement_type=MovementType.RECEIPT,
                quantity=Decimal("2.00"),
                location_id=loc_a_id,
                user_id=user_id,
                idempotency_key="unique-key-test",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # ORM immutability guards
        m1.quantity = Decimal("99.00")
        with pytest.raises(ValueError):
            db.commit()
        db.rollback()

        db.delete(m1)
        with pytest.raises(ValueError):
            db.commit()
        db.rollback()

        # ON DELETE RESTRICT blocks deleting item with movement history
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM items WHERE id = :id"), {"id": item_id})
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_postgres_concurrent_transfers_prevent_negative_stock(pg_session_factory, pg_seeded):
    app.dependency_overrides[get_db] = _override_pg_db(pg_session_factory)
    try:
        with TestClient(app) as c:
            token = c.post(
                "/api/v1/auth/login",
                data={"username": pg_seeded["manager_email"], "password": "PgPass123!"},
            ).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Seed 100 units at loc_a
            seed = c.post(
                "/api/v1/stock/movements",
                json={
                    "item_id": pg_seeded["item_id"],
                    "movement_type": "receipt",
                    "quantity": 100,
                    "location_id": pg_seeded["loc_a_id"],
                },
                headers=headers,
            )
            assert seed.status_code == 201

            barrier = threading.Barrier(10)

            def attempt_transfer():
                with TestClient(app) as tc:
                    barrier.wait()
                    return tc.post(
                        "/api/v1/stock/movements",
                        json={
                            "item_id": pg_seeded["item_id"],
                            "movement_type": "transfer",
                            "quantity": 20,
                            "source_location_id": pg_seeded["loc_a_id"],
                            "destination_location_id": pg_seeded["loc_b_id"],
                        },
                        headers=headers,
                    ).status_code

            with ThreadPoolExecutor(max_workers=10) as pool:
                statuses = list(pool.map(lambda _: attempt_transfer(), range(10)))

            assert statuses.count(201) == 5
            assert statuses.count(400) == 5

        db = pg_session_factory()
        try:
            assert get_location_stock(db, pg_seeded["item_id"], pg_seeded["loc_a_id"]) == Decimal("0.00")
            assert get_location_stock(db, pg_seeded["item_id"], pg_seeded["loc_b_id"]) == Decimal("100.00")
        finally:
            db.close()
    finally:
        app.dependency_overrides.clear()


def test_postgres_bidirectional_concurrent_transfers_no_deadlock(pg_session_factory, pg_seeded):
    app.dependency_overrides[get_db] = _override_pg_db(pg_session_factory)
    try:
        with TestClient(app) as c:
            token = c.post(
                "/api/v1/auth/login",
                data={"username": pg_seeded["manager_email"], "password": "PgPass123!"},
            ).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            for loc_id in (pg_seeded["loc_a_id"], pg_seeded["loc_b_id"]):
                assert (
                    c.post(
                        "/api/v1/stock/movements",
                        json={
                            "item_id": pg_seeded["item_id"],
                            "movement_type": "receipt",
                            "quantity": 100,
                            "location_id": loc_id,
                        },
                        headers=headers,
                    ).status_code
                    == 201
                )

            barrier = threading.Barrier(10)

            def transfer_dir(idx: int):
                src = pg_seeded["loc_a_id"] if idx % 2 == 0 else pg_seeded["loc_b_id"]
                dst = pg_seeded["loc_b_id"] if idx % 2 == 0 else pg_seeded["loc_a_id"]
                with TestClient(app) as tc:
                    barrier.wait()
                    return tc.post(
                        "/api/v1/stock/movements",
                        json={
                            "item_id": pg_seeded["item_id"],
                            "movement_type": "transfer",
                            "quantity": 5,
                            "source_location_id": src,
                            "destination_location_id": dst,
                        },
                        headers=headers,
                    ).status_code

            with ThreadPoolExecutor(max_workers=10) as pool:
                statuses = list(pool.map(transfer_dir, range(10)))

            assert all(s == 201 for s in statuses), f"Unexpected statuses: {statuses}"

        db = pg_session_factory()
        try:
            a_qty = get_location_stock(db, pg_seeded["item_id"], pg_seeded["loc_a_id"])
            b_qty = get_location_stock(db, pg_seeded["item_id"], pg_seeded["loc_b_id"])
            assert a_qty == Decimal("100.00")
            assert b_qty == Decimal("100.00")
        finally:
            db.close()
    finally:
        app.dependency_overrides.clear()


def test_postgres_concurrent_idempotency(pg_session_factory, pg_seeded):
    app.dependency_overrides[get_db] = _override_pg_db(pg_session_factory)
    try:
        with TestClient(app) as c:
            token = c.post(
                "/api/v1/auth/login",
                data={"username": pg_seeded["manager_email"], "password": "PgPass123!"},
            ).json()["access_token"]
            headers = {
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": "pg-concurrent-idem-1",
            }

            barrier = threading.Barrier(8)

            def send_dup():
                with TestClient(app) as tc:
                    barrier.wait()
                    res = tc.post(
                        "/api/v1/stock/movements",
                        json={
                            "item_id": pg_seeded["item_id"],
                            "movement_type": "receipt",
                            "quantity": 25,
                            "location_id": pg_seeded["loc_a_id"],
                        },
                        headers=headers,
                    )
                    return res.status_code, res.json()["id"]

            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: send_dup(), range(8)))

            codes = [r[0] for r in results]
            ids = {r[1] for r in results}
            assert codes.count(201) == 1
            assert codes.count(200) == 7
            assert len(ids) == 1

            # Conflicting payload with same key returns 409
            conflict = c.post(
                "/api/v1/stock/movements",
                json={
                    "item_id": pg_seeded["item_id"],
                    "movement_type": "receipt",
                    "quantity": 30,
                    "location_id": pg_seeded["loc_a_id"],
                },
                headers=headers,
            )
            assert conflict.status_code == 409

        db = pg_session_factory()
        try:
            assert get_location_stock(db, pg_seeded["item_id"], pg_seeded["loc_a_id"]) == Decimal("25.00")
            count = db.query(StockMovement).count()
            assert count == 1
        finally:
            db.close()
    finally:
        app.dependency_overrides.clear()


def test_postgres_concurrent_alert_dismissals_are_unique(pg_session_factory, pg_seeded):
    app.dependency_overrides[get_db] = _override_pg_db(pg_session_factory)
    try:
        with TestClient(app) as client:
            token = client.post(
                "/api/v1/auth/login",
                data={"username": pg_seeded["manager_email"], "password": "PgPass123!"},
            ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        barrier = threading.Barrier(8)

        def dismiss():
            with TestClient(app) as client:
                barrier.wait()
                response = client.post(
                    f"/api/v1/alerts/{pg_seeded['item_id']}/{pg_seeded['loc_a_id']}/dismiss",
                    headers=headers,
                )
                return response.status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(lambda _: dismiss(), range(8)))
        assert statuses == [200] * 8

        db = pg_session_factory()
        try:
            active = db.query(AlertDismissal).filter(
                AlertDismissal.item_id == pg_seeded["item_id"],
                AlertDismissal.location_id == pg_seeded["loc_a_id"],
                AlertDismissal.is_active.is_(True),
            ).count()
            assert active == 1
        finally:
            db.close()
    finally:
        app.dependency_overrides.clear()


def test_postgres_dashboard_overview_and_staff_isolation(pg_session_factory, pg_seeded):
    from app.models.staff_assignment import StaffLocationAssignment

    db = pg_session_factory()
    try:
        staff = User(
            email="pgstaff@example.com",
            hashed_password=get_password_hash("PgPass123!"),
            full_name="PG Staff",
            role=UserRole.STAFF,
            is_active=True,
        )
        db.add(staff)
        db.flush()
        db.add(
            StaffLocationAssignment(
                user_id=staff.id,
                location_id=pg_seeded["loc_a_id"],
                assigned_by_id=pg_seeded["manager_id"],
            )
        )
        db.add_all(
            [
                StockMovement(
                    item_id=pg_seeded["item_id"],
                    movement_type=MovementType.RECEIPT,
                    quantity=Decimal("40.00"),
                    location_id=pg_seeded["loc_a_id"],
                    user_id=pg_seeded["manager_id"],
                ),
                StockMovement(
                    item_id=pg_seeded["item_id"],
                    movement_type=MovementType.RECEIPT,
                    quantity=Decimal("25.00"),
                    location_id=pg_seeded["loc_b_id"],
                    user_id=pg_seeded["manager_id"],
                ),
                StockMovement(
                    item_id=pg_seeded["item_id"],
                    movement_type=MovementType.TRANSFER,
                    quantity=Decimal("10.00"),
                    source_location_id=pg_seeded["loc_a_id"],
                    destination_location_id=pg_seeded["loc_b_id"],
                    user_id=pg_seeded["manager_id"],
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    app.dependency_overrides[get_db] = _override_pg_db(pg_session_factory)
    try:
        with TestClient(app) as c:
            mgr_tok = c.post(
                "/api/v1/auth/login",
                data={"username": pg_seeded["manager_email"], "password": "PgPass123!"},
            ).json()["access_token"]
            staff_tok = c.post(
                "/api/v1/auth/login",
                data={"username": "pgstaff@example.com", "password": "PgPass123!"},
            ).json()["access_token"]

            mgr_dash = c.get(
                "/api/v1/dashboard",
                headers={"Authorization": f"Bearer {mgr_tok}"},
            )
            assert mgr_dash.status_code == 200
            mdata = mgr_dash.json()
            assert mdata["kpis"]["total_stock_quantity"] == "65.00"
            assert mdata["kpis"]["total_stock_movements"] == 3
            assert len(mdata["weekly_activity"]) == 8
            assert mdata["weekly_activity"][-1]["receipt_quantity"] == "65.00"
            assert mdata["weekly_activity"][-1]["transfer_quantity"] == "10.00"

            staff_dash = c.get(
                "/api/v1/dashboard",
                headers={"Authorization": f"Bearer {staff_tok}"},
            )
            assert staff_dash.status_code == 200
            sdata = staff_dash.json()
            assert sdata["kpis"]["total_active_locations"] == 1
            assert sdata["kpis"]["total_stock_quantity"] == "30.00"
            assert [l["location_code"] for l in sdata["locations"]] == ["PG-A"]
            assert sdata["kpis"]["total_stock_movements"] == 2
    finally:
        app.dependency_overrides.clear()
