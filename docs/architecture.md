# Architecture

## Moving pieces and how they talk to each other

The system has three main components:

1. **React Frontend** (Vite dev server on port 5173)
   - Single-page application built with React 18 and Vite 5
   - Styled with Tailwind CSS v3
   - Communicates with the backend via JSON REST API over HTTP
   - In development, Vite proxies `/api` and `/health` requests to the backend

2. **FastAPI Backend** (Uvicorn on port 8080)
   - Python application using FastAPI framework
   - Modular folder structure: `models/`, `schemas/`, `routers/`, `services/`, `core/`, `dependencies/`
   - Exposes REST endpoints under `/api/v1/` and a root `/health` check
   - Connects to PostgreSQL via SQLAlchemy ORM with psycopg2 driver
   - Uses Alembic for database schema migrations
   - CORS middleware allows the frontend origin

3. **PostgreSQL Database** (port 5434 locally)
   - Stores all persistent application data
   - Schema managed entirely through Alembic migrations
   - 9 application tables covering users, locations, items, stock movements, audit logs, notes, and alert dismissals

## Where each piece runs

- **Frontend**: Runs in the user's browser. During development, the Vite dev server runs on `localhost:5173`.
- **Backend**: Runs as a Uvicorn process on `localhost:8080`. In production, would be deployed on a service like Render.
- **Database**: Runs as a PostgreSQL server on `localhost:5434` (Homebrew postgresql@16). In production, would be a managed service like Supabase or Render PostgreSQL.

## Request path for one representative user action

**Example: Health check page load**

1. User opens `http://localhost:5173` in a browser
2. Vite dev server serves `index.html` and the React bundle
3. React `App` component mounts and issues `fetch('http://localhost:8080/health')`
4. FastAPI receives the GET request on the `/health` route
5. The route handler depends on `get_db()`, which yields a SQLAlchemy `Session`
6. The handler executes `SELECT 1` against PostgreSQL to verify connectivity
7. FastAPI returns `{"status": "ok", "database": "connected", "version": "0.1.0", ...}`
8. React renders the system status cards based on the response

## What I decided not to build (yet)

- **Authentication and authorization** — deferred to Phase 2. The User model and roles are defined in the schema, but no JWT/session logic or login endpoints exist yet.
- **CRUD APIs** — no item, location, category, or user management endpoints. Only the health check is implemented.
- **Stock movement logic** — the `stock_movements` table exists, but no receipt/issue/transfer/adjustment endpoints or ledger computation.
- **Dashboard and analytics** — the frontend shows only a system status page, not the business dashboard.
- **CSV import/export** — no bulk operations.
- **Low-stock alerts** — the `alert_dismissals` table is in place, but no alert computation or badge logic.
