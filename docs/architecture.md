# Architecture

## Moving pieces and how they talk to each other

The system has three main components:

1. **React Frontend** (Vite dev server on port 5173)
   - Single-page application built with React 18 and Vite 5
   - Styled with Tailwind CSS v3
   - Communicates with the backend via REST API (`frontend/src/api.js`) with Bearer JWT persistence in `localStorage`
   - In development, Vite proxies `/api` and `/health` requests to the backend
   - Implemented views: Login, Dashboard (KPIs, category & location summaries, 8-week activity chart, sortable/paginated recent movements), Items Catalog (search/filters/sorting/pagination, categories, CSV bulk import, audit timeline & permanent notes), Stock Ledger (receipt, issue, transfer, manager adjustment, receipt CSV bulk import, stock CSV export, derived stock positions, movement history), Locations & Staff Assignments, and System Status

2. **FastAPI Backend** (Uvicorn on port 8080)
   - Python application using FastAPI framework and Pydantic V2 schemas
   - Modular folder structure: `auth/`, `models/`, `schemas/`, `routers/`, `services/`, `core/`, `dependencies/`
   - Exposes REST endpoints under `/api/v1/` (`auth`, `admin`, `categories`, `locations`, `items`, `stock`, `alerts`, `dashboard`, `health`) and root `/health`
   - Authentication uses Passlib `bcrypt` password hashing, `python-jose` HS256 JWTs, and `OAuth2PasswordRequestForm`
   - Stock ledger mutations run in `services/stock.py` with deterministic row-level locking (`SELECT ... FOR UPDATE`), `Idempotency-Key` + `request_hash` deduplication/conflict detection, and server-side role/location enforcement
   - Dashboard analytics run in `services/dashboard.py` (`/api/v1/dashboard` and `/api/v1/dashboard/recent-movements`) using SQL date/movement aggregation, derived ledger stock balances via `get_stock_matrix`, and server-side staff location scoping
   - CSV bulk operations run in `services/csv_ops.py` (`/api/v1/items/import`, `/api/v1/stock/import-receipts`, `/api/v1/stock/export`) with per-row error reporting, ledger/idempotency reuse, and staff location scoping
   - Low-stock alerts are derived per active item and active location from the immutable stock ledger; `services/alerts.py` applies user location scope and maintains location-specific dismissal episodes in `alert_dismissals`. A stock recovery closes the dismissal episode in the movement transaction.
   - Connects to PostgreSQL via SQLAlchemy ORM with `psycopg2-binary` driver and Alembic migrations

3. **PostgreSQL Database** (port 5434 locally)
   - Stores all persistent application data across 9 tables managed by Alembic migrations
   - Enforces check, unique, and `ON DELETE RESTRICT` / `CASCADE` foreign-key constraints directly in the database

## Where each piece runs

- **Frontend**: Runs in the user's browser (`localhost:5173` in development).
- **Backend**: Runs as a Uvicorn process (`localhost:8080` in development).
- **Database**: Runs as a PostgreSQL server (`localhost:5434` locally).

## Request path for one representative user action

**Example: Recording a stock transfer**

1. User submits the transfer form in `StockView.jsx` with a client-generated `Idempotency-Key` header.
2. `POST /api/v1/stock/movements` authenticates the Bearer JWT via `get_current_active_user` and validates the payload with `StockMovementCreate`.
3. `services/stock.py` verifies role/location authorization (staff must be assigned to both source and destination locations), checks `idempotency_key` + `request_hash`, locks the `Item` and `Location` rows in ascending ID order with `FOR UPDATE`, derives source on-hand stock from `stock_movements`, rejects insufficient stock, and inserts the immutable movement row before committing.

## Low-stock alerts

- `GET /api/v1/alerts` lists current, undismissed low-stock positions with item, location, available quantity, and reorder level.
- `GET /api/v1/alerts/count` supplies the location-scoped count used in navigation.
- `POST /api/v1/alerts/{item_id}/{location_id}/dismiss` hides the active episode. Dismissals persist while stock remains at or below reorder and reappear after a recovery followed by another decline.
- Managers see active locations globally; staff see only assigned locations. Archived items and inactive locations are excluded.
- Alert state is derived from `stock_movements`; dismissal rows only record whether the current low-stock episode has been acknowledged.
