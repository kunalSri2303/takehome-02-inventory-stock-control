"""Seed a fresh database with public demo accounts and realistic stock activity.

Run from backend/ after `alembic upgrade head`:

    python -m scripts.seed_demo_data

The script refuses to run when any user already exists, so it can never
overwrite or mix with real data.

To make the demo logins work on a database that already has data (for example
an older local database), run with --accounts-only. That creates or updates
only the three demo accounts (password, role, active flag) and assigns the
staff accounts to the demo location codes that exist. Nothing else changes. The demo passwords below are intentionally
public: the assignment asks for demo credentials for every role to be
published in SUBMISSION.md and they are shown on the login screen. Never use
this script against a database holding real accounts.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import argparse
import random
import sys

from app.auth.security import get_password_hash
from app.core.database import SessionLocal
from app.models.audit_log import ItemAuditLog
from app.models.category import Category
from app.models.item import Item
from app.models.item_note import ItemNote
from app.models.location import Location
from app.models.staff_assignment import StaffLocationAssignment
from app.models.stock_movement import AdjustmentDirection, MovementType, StockMovement
from app.models.user import User, UserRole

# Keep in sync with frontend/src/components/LoginView.jsx and SUBMISSION.md.
# Staff location access by location code.
DEMO_STAFF_LOCATIONS = {
    "staff@example.com": ["WH-MAIN", "RT-NORTH"],
    "staff.south@example.com": ["RT-SOUTH"],
}
DEMO_ACCOUNTS = [
    ("manager@example.com", "DemoManager#2026", "Maya Manager", UserRole.MANAGER),
    ("staff@example.com", "DemoStaff#2026", "Sam Staff", UserRole.STAFF),
    ("staff.south@example.com", "DemoStaff#2026", "Riya South", UserRole.STAFF),
]

LOCATIONS = [
    ("Main Warehouse", "WH-MAIN", "Central receiving and bulk storage"),
    ("Retail North", "RT-NORTH", "North retail floor"),
    ("Retail South", "RT-SOUTH", "South retail floor"),
]

CATEGORIES = [
    ("Fasteners", "Screws, bolts, anchors"),
    ("Electrical", "Cables, switches, fittings"),
    ("Plumbing", "Pipes, valves, fittings"),
    ("Safety", "PPE and site safety gear"),
    ("Tools", "Hand and power tools"),
]

# sku, name, category, unit, reorder level
ITEMS = [
    ("FST-001", "Wood screw 4x40mm (box of 200)", "Fasteners", "box", 20),
    ("FST-002", "Hex bolt M10x60", "Fasteners", "pcs", 150),
    ("FST-003", "Wall plug 8mm (pack of 100)", "Fasteners", "pack", 15),
    ("ELE-001", "Copper cable 2.5mm (100m roll)", "Electrical", "roll", 8),
    ("ELE-002", "Single pole switch", "Electrical", "pcs", 40),
    ("ELE-003", "LED bulb 9W B22", "Electrical", "pcs", 60),
    ("PLB-001", "PVC pipe 20mm (3m)", "Plumbing", "length", 30),
    ("PLB-002", "Brass ball valve 1/2in", "Plumbing", "pcs", 25),
    ("PLB-003", "PTFE thread tape", "Plumbing", "roll", 50),
    ("SAF-001", "Safety helmet, white", "Safety", "pcs", 15),
    ("SAF-002", "Nitrile gloves L (box of 100)", "Safety", "box", 12),
    ("SAF-003", "Hi-vis vest", "Safety", "pcs", 20),
    ("TLS-001", "Claw hammer 16oz", "Tools", "pcs", 10),
    ("TLS-002", "Cordless drill 18V", "Tools", "pcs", 5),
    ("TLS-003", "Tape measure 5m", "Tools", "pcs", 15),
]


def sync_demo_accounts() -> int:
    """Create or update only the demo accounts; leave all other data untouched."""
    db = SessionLocal()
    try:
        users = {}
        for email, password, name, role in DEMO_ACCOUNTS:
            user = db.query(User).filter(User.email == email).first()
            if user is None:
                user = User(email=email, full_name=name)
                db.add(user)
                print(f"created  {email}")
            else:
                print(f"updated  {email}")
            user.hashed_password = get_password_hash(password)
            user.role = role
            user.is_active = True
            users[email] = user
        db.flush()

        manager = users["manager@example.com"]
        for email, codes in DEMO_STAFF_LOCATIONS.items():
            for code in codes:
                loc = db.query(Location).filter(Location.code == code).first()
                if loc is None:
                    print(f"  skip assignment: location {code} does not exist")
                    continue
                exists = (
                    db.query(StaffLocationAssignment)
                    .filter_by(user_id=users[email].id, location_id=loc.id)
                    .first()
                )
                if exists is None:
                    db.add(
                        StaffLocationAssignment(
                            user_id=users[email].id,
                            location_id=loc.id,
                            assigned_by_id=manager.id,
                        )
                    )
                    print(f"  assigned {email} -> {code}")
        db.commit()
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--accounts-only",
        action="store_true",
        help="only create/update the demo accounts on an existing database",
    )
    if parser.parse_args().accounts_only:
        return sync_demo_accounts()

    rng = random.Random(42)
    db = SessionLocal()
    try:
        if db.query(User).first():
            print(
                "Users already exist; refusing to seed demo data. "
                "Use --accounts-only to just add the demo logins.",
                file=sys.stderr,
            )
            return 1

        now = datetime.now(timezone.utc)
        start = now - timedelta(weeks=9)

        users = {}
        for email, password, name, role in DEMO_ACCOUNTS:
            user = User(
                email=email,
                hashed_password=get_password_hash(password),
                full_name=name,
                role=role,
                is_active=True,
            )
            db.add(user)
            users[email] = user

        locations = {}
        for name, code, description in LOCATIONS:
            loc = Location(name=name, code=code, description=description, is_active=True)
            db.add(loc)
            locations[code] = loc

        categories = {}
        for name, description in CATEGORIES:
            cat = Category(name=name, description=description)
            db.add(cat)
            categories[name] = cat
        db.flush()

        manager = users["manager@example.com"]
        staff = users["staff@example.com"]
        staff_south = users["staff.south@example.com"]
        for email, codes in DEMO_STAFF_LOCATIONS.items():
            for code in codes:
                db.add(
                    StaffLocationAssignment(
                        user_id=users[email].id,
                        location_id=locations[code].id,
                        assigned_by_id=manager.id,
                    )
                )

        items = []
        for sku, name, cat, unit, reorder in ITEMS:
            item = Item(
                sku=sku,
                name=name,
                description=f"{name} — demo stock item",
                unit_of_measure=unit,
                reorder_level=Decimal(reorder),
                category_id=categories[cat].id,
                is_archived=False,
            )
            db.add(item)
            items.append(item)
        db.flush()

        for item in items:
            db.add(
                ItemAuditLog(
                    item_id=item.id,
                    changed_by_id=manager.id,
                    action="created",
                    new_value=f"{item.sku} - {item.name}",
                    created_at=start,
                )
            )

        # Track balances so the generated ledger never goes negative.
        balance = {(item.id, loc.id): Decimal(0) for item in items for loc in locations.values()}
        wh = locations["WH-MAIN"]
        stores = [locations["RT-NORTH"], locations["RT-SOUTH"]]

        def actor_for(loc):
            if loc.code == "RT-SOUTH":
                return staff_south
            return rng.choice([manager, staff])

        def add(item, kind, qty, when, location=None, src=None, dst=None, user=None, **extra):
            db.add(
                StockMovement(
                    item_id=item.id,
                    movement_type=kind,
                    quantity=Decimal(qty),
                    location_id=location.id if location else None,
                    source_location_id=src.id if src else None,
                    destination_location_id=dst.id if dst else None,
                    user_id=(user or manager).id,
                    created_at=when,
                    **extra,
                )
            )

        # Opening receipts into the warehouse.
        for item in items:
            qty = int(item.reorder_level) * rng.randint(4, 7)
            add(item, MovementType.RECEIPT, qty, start + timedelta(hours=2), location=wh)
            balance[(item.id, wh.id)] += qty

        # Stock each retail floor comfortably above its reorder level.
        for item in items:
            for store in stores:
                qty = int(item.reorder_level) * 2
                add(item, MovementType.TRANSFER, qty, start + timedelta(hours=6), src=wh, dst=store)
                balance[(item.id, wh.id)] -= qty
                balance[(item.id, store.id)] += qty

        # Eight weeks of activity: restocks, transfers to stores, sales issues.
        for week in range(8, -1, -1):
            for _ in range(rng.randint(10, 16)):
                item = rng.choice(items)
                when = now - timedelta(weeks=week, days=rng.random() * 6, hours=rng.random() * 8)
                if when >= now:
                    when = now - timedelta(minutes=rng.randint(5, 240))
                reorder = int(item.reorder_level)
                action = rng.random()
                if action < 0.25:
                    qty = reorder * rng.randint(1, 3)
                    add(item, MovementType.RECEIPT, qty, when, location=wh, user=actor_for(wh))
                    balance[(item.id, wh.id)] += qty
                elif action < 0.5:
                    store = rng.choice(stores)
                    qty = min(balance[(item.id, wh.id)], max(1, reorder // 2 + rng.randint(0, reorder)))
                    if qty > 0:
                        add(item, MovementType.TRANSFER, qty, when, src=wh, dst=store, user=manager)
                        balance[(item.id, wh.id)] -= qty
                        balance[(item.id, store.id)] += qty
                else:
                    loc = rng.choice([wh, *stores])
                    qty = min(balance[(item.id, loc.id)], max(1, rng.randint(1, max(2, reorder // 2))))
                    if qty > 0:
                        add(item, MovementType.ISSUE, qty, when, location=loc, user=actor_for(loc))
                        balance[(item.id, loc.id)] -= qty

        # A few deliberate low-stock situations so the alerts page has content.
        for sku in ("TLS-002", "SAF-001", "ELE-001"):
            item = next(i for i in items if i.sku == sku)
            on_hand = balance[(item.id, wh.id)]
            target = Decimal(int(item.reorder_level) // 2)
            if on_hand > target:
                add(
                    item,
                    MovementType.ISSUE,
                    on_hand - target,
                    now - timedelta(hours=3),
                    location=wh,
                    user=staff,
                )
                balance[(item.id, wh.id)] = target

        # One recorded adjustment with a reason (cycle-count shortfall).
        gloves = next(i for i in items if i.sku == "SAF-002")
        if balance[(gloves.id, wh.id)] >= 2:
            add(
                gloves,
                MovementType.ADJUSTMENT,
                2,
                now - timedelta(days=2),
                location=wh,
                adjustment_direction=AdjustmentDirection.DECREASE,
                reason="Cycle count: 2 boxes damaged by water leak",
            )

        # History entries: a field change and staff notes.
        hammer = next(i for i in items if i.sku == "TLS-001")
        db.add(
            ItemAuditLog(
                item_id=hammer.id,
                changed_by_id=manager.id,
                action="updated",
                field_name="reorder_level",
                old_value="8.00",
                new_value="10.00",
                created_at=now - timedelta(days=10),
            )
        )
        db.add(
            ItemNote(
                item_id=gloves.id,
                author_id=staff.id,
                note="Water leak near bay 4 damaged two boxes; reported to facilities.",
                created_at=now - timedelta(days=2),
            )
        )
        db.add(
            ItemNote(
                item_id=next(i for i in items if i.sku == "TLS-002").id,
                author_id=staff.id,
                note="Supplier says next batch of drills arrives in two weeks.",
                created_at=now - timedelta(hours=2),
            )
        )

        db.commit()
        print("Demo data seeded. Accounts:")
        for email, password, _, role in DEMO_ACCOUNTS:
            print(f"  {role.value:<8} {email}  /  {password}")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
