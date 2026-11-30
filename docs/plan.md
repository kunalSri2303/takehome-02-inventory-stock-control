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

### Phase 2 — Auth & Core CRUD APIs (planned, not yet built)
- JWT authentication
- User, item, location, category CRUD endpoints
- Role-based access control

### Phase 3 — Stock Movements & Business Logic (planned, not yet built)
- Stock receipt, issue, transfer, adjustment endpoints
- Ledger-based on-hand computation
- Location assignment enforcement

### Phase 4 — Dashboard, CSV, Alerts & Polish (planned, not yet built)
- Dashboard with aggregation queries
- CSV import/export
- Low-stock alerts with dismissal logic
- Item timeline (audit logs + notes)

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
