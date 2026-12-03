# Plan

## How I broke the work into sessions

I planned the project in four broad phases, with Phase 1 as the foundation:

### Phase 1 — Project Setup & Database Architecture (~2 hours)
- Set up separate frontend and backend directories
- Initialize React + Vite + Tailwind CSS frontend
- Initialize FastAPI backend with modular folder structure
- Design and implement all database models
- Configure PostgreSQL, SQLAlchemy, and Alembic
- Run initial migration, verify database tables
- Create health-check endpoint and landing page
- Configure CORS and environment variables

### Phase 2 — Auth & Core CRUD APIs (completed)
- JWT authentication (PyJWT), Passlib `bcrypt` hashing, `OAuth2PasswordRequestForm`
- User, staff assignment, item, location, and category CRUD endpoints
- Role-based access control and server-side search/filter/sort/pagination

### Phase 3 — Item History & Notes (completed)
- Immutable `ItemAuditLog` tracking on item creation, field updates, archive, and restore
- Immutable `ItemNote` timeline entries

### Phase 4 — Stock Ledger & Movement Engine (completed)
- Stock receipt, issue, transfer, and adjustment endpoints with `adjustment_direction`
- Ledger-based on-hand computation (`services/stock.py`)
- Deterministic row locking, idempotency key deduplication/conflict detection, and location assignment enforcement
- Frontend views for Auth, Items, Stock Ledger, Locations & Staff, and System Status

### Phase 5 — Dashboard & Stock Analytics (completed)
- Dashboard KPIs, category-wise and location-wise stock summaries (`services/dashboard.py`, `routers/dashboard.py`)
- Eight-week UTC stock activity analytics across receipts, issues, transfers, and adjustments
- Sortable/paginated recent stock activity with manager/staff location isolation
- React `DashboardView` with responsive charts and role-scoped views

### Phase 6 — CSV Import/Export & Audit History (completed)
- Item bulk CSV import (`/api/v1/items/import`) with per-row validation and `ItemAuditLog` creation
- Receipt bulk CSV import (`/api/v1/stock/import-receipts`) reusing `create_stock_movement`, ledger rules, idempotency, and staff location authorization
- Ledger-derived stock CSV export (`/api/v1/stock/export`) scoped to accessible locations
- ORM-level immutability listeners on `ItemAuditLog` and `ItemNote` alongside timeline endpoints
- Frontend `CsvImportPanel`, Item CSV import, Receipt CSV import, and Stock CSV export download

### Phase 7 — Low-Stock Alerts (completed)
- Per-location, ledger-derived alerts for active items at or below reorder at active locations
- Location-level dismissal persistence, episode recovery/reappearance, and race-safe duplicate handling
- Authenticated list/count/dismiss APIs with manager and staff location scoping
- Navigation badge and low-stock alert table with dismissal, loading, empty, and error states
- Tests cover threshold edges, movements, recovery, isolation, archived items, and inactive locations

### Phase 8 — Final verification and deployment preparation
- Completed backend/PostgreSQL regression, migration, lint, production build, and Chromium end-to-end verification; see `SUBMISSION.md` for measured results.
- Added provider-neutral environment, startup, migration, and deployment guidance.
- No hosting target was selected and no deployment was performed.

## What order I built in, and why

1. **Database models first** — the schema is the foundation. Getting the table structure right means the API and frontend have clear contracts to build against.
2. **Backend skeleton next** — FastAPI app with config, database session, and health check. This validates the full connection chain before writing any business logic.
3. **Frontend last in Phase 1** — the frontend is intentionally thin at this stage: a landing page that proves Tailwind works and the backend is reachable.
4. **Alembic migrations before manual table creation** — using Alembic from day one means the database schema is version-controlled and reproducible on any machine.

## What I estimated versus what it actually took

| Task | Estimated | Actual |
|------|-----------|--------|
| Project scaffolding (backend + frontend dirs) | 15 min | 20 min |
| Database model design and implementation | 30 min | 25 min |
| SQLAlchemy + Alembic configuration | 20 min | 30 min (debugging psycopg2 vs psycopg driver, Tailwind v4 vs v3 compat) |
| Health check endpoint + tests | 15 min | 10 min |
| Frontend setup + Tailwind + landing page | 20 min | 25 min (Tailwind v4/Vite 5 PostCSS incompatibility) |
| Documentation | 15 min | 15 min |
| **Total Phase 1** | **~2 hours** | **~2 hours** |

## What I cut when I ran short

Nothing was cut from Phase 1 — all planned tasks were completed. Future phases will assess time more carefully, but this phase was scoped conservatively to build a solid foundation.
