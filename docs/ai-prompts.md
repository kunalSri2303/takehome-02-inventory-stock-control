# AI prompts

## Phase 1: Project Setup & Database Architecture

### Prompt

The full Phase 1 prompt was provided to an AI assistant (Antigravity / Claude) as a single structured instruction covering:
- Reading all existing documentation (README.md, docs/*.md)
- Setting up separate frontend (React + Vite + Tailwind CSS) and backend (Python + FastAPI) directories
- Configuring PostgreSQL with SQLAlchemy and Alembic
- Creating all initial database models (users, locations, staff assignments, categories, items, stock movements, audit logs, item notes, alert dismissals)
- Implementing a health-check endpoint and landing page
- Configuring CORS, environment variables, and `.env.example` files
- Running migrations and verifying the full stack
- Updating documentation

The prompt included explicit engineering rules: no hardcoded credentials, no storing on-hand stock directly, append-only ledger design for movements, no premature implementation of future phases.

### What I got

The AI produced:
- A working backend with all 9 models, Alembic migration, health endpoint, and 3 passing tests
- A working frontend with Tailwind CSS and a system status landing page
- Proper `.env` / `.env.example` separation
- All documentation updates

### What I corrected

1. **SQLAlchemy dialect issue** — SQLAlchemy 2.1 changed the default `postgresql://` dialect to expect the `psycopg` (v3) package, but I had installed `psycopg2-binary`. The connection URL had to be changed to `postgresql+psycopg2://` explicitly, and the config was updated to auto-convert URLs.

2. **Pydantic Settings parsing of CORS_ORIGINS** — The initial `Settings` class declared `CORS_ORIGINS` as `List[str]`, which pydantic-settings tried to JSON-parse from the `.env` file's comma-separated value and threw a `JSONDecodeError`. Fixed by using a raw string field with a `validation_alias` and a `@property` to parse it manually.

3. **Tailwind CSS v4 / Vite 5 incompatibility** — The initial `npm install -D tailwindcss` installed v4, which requires `@tailwindcss/postcss` as the PostCSS plugin. That package uses ESM-only imports that fail under Vite 5's CJS-based PostCSS loader on Node 20. Downgraded to `tailwindcss@3` and used the standard `tailwindcss` PostCSS plugin, which resolved all build errors.

4. **PostgreSQL port conflict** — The local machine had two PostgreSQL installations (EDB PostgreSQL 17 on port 5432, and PostgreSQL 18 on port 5433). The Homebrew `postgresql@16` was not running. Started it on port 5434 to avoid conflicts and updated `postgresql.conf` to persist the port.
