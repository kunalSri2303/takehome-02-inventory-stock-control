# Setup, API, and deployment

## Environment variables

Set local configuration in the process environment or `backend/.env`; production
configuration must be injected by the hosting platform. Do not commit `.env` files.
The PostgreSQL database URL is required in every environment. Production startup
also requires `APP_ENV=production`, a strong JWT signing key, a remote PostgreSQL
host, and exact HTTPS CORS origins. Startup validation does not print secret values.

| Variable | Description |
|---|---|
| `APP_ENV` | `development` by default. Set to `production` on the API host to enable strict key, database, and CORS validation. |
| `DATABASE_URL` | Required PostgreSQL SQLAlchemy URL. Use the provider's private connection URL and TLS option when required. |
| `SECRET_KEY` | Optional in development (a fresh process-local random key is generated if absent); production requires at least 32 UTF-8 bytes and rejects obviously repetitive values. Generate a random key using the steps below and store it in the host's secret manager. |
| `CORS_ORIGINS` | Comma-separated or JSON list of exact browser origins allowed to call the API. Production requires HTTPS origins and rejects `*`, paths, credentials, and non-HTTPS origins. |
| `ALGORITHM` | Fixed to `HS256`; the application rejects other configured algorithms. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime in minutes; defaults to 30. |
| `PROJECT_NAME` | Optional API display name. |
| `VERSION` | Optional release version returned by health endpoints. |
| `API_V1_STR` | Optional API prefix; defaults to `/api/v1`. Change only with a coordinated frontend and proxy update. |
| `VITE_API_URL` | Frontend build-time API origin. Leave unset in local development to use the Vite proxy; set it to the public API origin for a static production build. |

Never put credentials in `VITE_API_URL`, browser code, documentation, or committed
configuration. The frontend only needs the API origin; authentication uses bearer
tokens.

## Local setup

1. Install PostgreSQL and create an empty development database.
2. Configure `DATABASE_URL` and `APP_ENV=development` in the environment or `backend/.env`. A missing development `SECRET_KEY` is generated in memory and changes on each restart.
3. Install backend dependencies and apply migrations:

   ```sh
   cd backend
   python -m venv .venv
   . .venv/bin/activate
   python -m pip install -r requirements-dev.txt
   alembic upgrade head
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
   ```

4. In a second terminal, install and run the frontend:

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

   Open `http://localhost:5173`. Vite proxies `/api` and `/health` to port 8080.

5. Create the initial manager with the one-time bootstrap command below. The
   application does not ship with a default account.

## API endpoints and authorization

Except where marked public, send `Authorization: Bearer <access_token>`. Login
accepts OAuth2 form fields `username` (the email address) and `password`.

| Method and path | Access |
|---|---|
| `GET /`, `GET /health`, `GET /api/v1/health` | Public; health response omits database driver details. |
| `POST /api/v1/auth/login` | Public; returns a JWT. |
| `GET /api/v1/auth/me` | Any active authenticated user. |
| `GET /api/v1/categories`, `GET /api/v1/categories/{id}` | Authenticated. |
| `POST /api/v1/categories`, `PUT /api/v1/categories/{id}`, `DELETE /api/v1/categories/{id}` | Manager. |
| `GET /api/v1/locations` | Manager sees all; staff sees assigned locations. |
| `GET /api/v1/locations/{id}` | Manager or staff assigned to that location. |
| `POST /api/v1/locations`, `PUT /api/v1/locations/{id}` | Manager. |
| `GET /api/v1/admin/users`, `GET /api/v1/admin/assignments` | Manager. |
| `POST /api/v1/admin/staff`, `POST /api/v1/admin/assignments`, `DELETE /api/v1/admin/assignments/{id}`, `PATCH /api/v1/admin/users/{id}` | Manager. |
| `GET /api/v1/items`, `GET /api/v1/items/{id}` | Authenticated; stock quantities are scoped to assigned staff locations. |
| `POST /api/v1/items`, `PUT /api/v1/items/{id}`, `POST /api/v1/items/{id}/archive`, `POST /api/v1/items/{id}/restore`, `DELETE /api/v1/items/{id}` | Manager. |
| `GET /api/v1/items/{id}/timeline`, `POST /api/v1/items/{id}/notes` | Authenticated; notes and history are immutable. |
| `POST /api/v1/items/import` | Manager. |
| `POST /api/v1/stock/movements` | Manager or assigned staff; staff must be assigned to every involved location. Adjustments are manager-only. Send `Idempotency-Key` to deduplicate a retry. |
| `GET /api/v1/stock/movements`, `GET /api/v1/stock/movements/{id}`, `GET /api/v1/stock/items/{id}`, `GET /api/v1/stock/locations/{id}`, `GET /api/v1/stock/summary` | Authenticated and location-scoped for staff. |
| `POST /api/v1/stock/import-receipts` | Manager or staff assigned to each imported location. |
| `GET /api/v1/stock/export` | Authenticated and location-scoped for staff. |
| `GET /api/v1/alerts`, `GET /api/v1/alerts/count` | Active low-stock alerts scoped to active locations visible to the user. |
| `POST /api/v1/alerts/{item_id}/{location_id}/dismiss` | Manager or staff assigned to the location. |
| `GET /api/v1/dashboard`, `GET /api/v1/dashboard/recent-movements` | Authenticated; location-scoped for staff. |

The canonical request/response schemas and interactive endpoint descriptions are
served by FastAPI at `/api/v1/openapi.json` and `/docs`.

## Production build and startup

No hosting provider is configured or selected. These steps apply to a conventional
managed PostgreSQL service, an API host, and a static frontend host; adapt the host's
port and secret-injection mechanisms without putting secrets in build artifacts.

1. Provision a remote PostgreSQL database and inject `APP_ENV=production`,
   `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` as server settings. Set CORS to
   the exact HTTPS frontend origin; startup rejects loopback database hosts and
   local, HTTP, or wildcard CORS origins.
2. Install backend dependencies from `backend/` using `python -m pip install -r
   requirements.txt`.
3. Run `alembic upgrade head` as a release step against the intended database.
4. Create the initial manager through the one-time bootstrap procedure below.
5. Start the API behind the host's HTTPS proxy:

   ```sh
   python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}"
   ```

6. From `frontend/`, install lockfile-pinned packages and build static files:

   ```sh
   npm ci
   VITE_API_URL=https://api.example.invalid npm run build
   ```

   Publish the generated `frontend/dist/` directory on a static host and configure
   that host to serve `index.html` for SPA routes. Replace the example API origin
   with the actual HTTPS API origin before building.

   `VITE_API_URL` is compiled into the public JavaScript bundle, so it must contain
   only the API origin and never credentials or secret values.

7. Check `/health` after startup. It verifies database connectivity; it is not a
   readiness check for migration state or the frontend host.

The application does not implement TLS termination, a reverse proxy, database
backups, automated manager seeding, or a platform-specific health/readiness probe.
Configure these through the selected host. Do not publish `/docs` publicly if the
deployment policy requires private API documentation; the current app exposes it.

## Initial manager bootstrap

There is no default manager or public manager-registration endpoint. After applying
migrations, run this from `backend/` in a trusted terminal with the production
environment loaded:

```sh
python scripts/create_initial_manager.py
```

The command prompts for email, full name, and password without echoing the password.
It refuses to run if a manager already exists. Never store the initial password in
source, build output, or this repository. Then sign in and create staff accounts
through the manager UI.

## Public demo data

For the public demo deployment, seed an empty database instead of bootstrapping
a manager. From `backend/`, after `alembic upgrade head`:

```sh
python -m scripts.seed_demo_data
```

It creates three locations, five categories, fifteen items, nine weeks of
receipts, issues, transfers and one adjustment, a few notes and field changes,
and three public demo accounts (one manager, two staff with different locations).
It refuses to run if any user exists, so it can't mix demo data into a real
database. The demo passwords are public on purpose: they are listed in
`SUBMISSION.md` and on the login screen.

If the database already has users (an older local database, for example), the
full seed refuses to run. To just make the demo logins work there, run
`python -m scripts.seed_demo_data --accounts-only`: it creates or resets only the
three demo accounts and their location assignments, and changes nothing else. The frontend shows them unless it is
built with `VITE_SHOW_DEMO_ACCOUNTS=false`, so set that for any non-demo deployment.

## Production signing key

Generate a fresh key in a trusted terminal, then place it directly in the selected
host's encrypted secret manager. Do not add it to this repository, `frontend/.env`,
`VITE_API_URL`, shell scripts, or a deployment build artifact:

```sh
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

The generated value has 48 random bytes before URL-safe encoding. Inject it as
`SECRET_KEY` and set `APP_ENV=production` before starting Uvicorn. Startup refuses
a missing or short key, a non-PostgreSQL/loopback database URL, or anything other
than exact HTTPS CORS origins. Rotating this key invalidates existing JWTs, so
coordinate the change with active users.

## Migrations

Run migrations from `backend/` with the same environment as the API:

```sh
alembic upgrade head
alembic current
alembic check
```

Use a disposable database for a fresh-history or rollback exercise. The PostgreSQL
integration suite appends `_test` to the configured database name, applies Alembic
migrations, and truncates its test tables between cases. Never aim the suite at
production.

## Test commands

```sh
# backend, from backend/
python -m pytest -q
python -m pytest -q -m postgres

# frontend, from frontend/
npm ci
npm run lint
npm run build
```

Current verified results are recorded in [`../SUBMISSION.md`](../SUBMISSION.md).
