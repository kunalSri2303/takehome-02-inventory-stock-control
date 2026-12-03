# Submission summary

## Links

- **Public repository:** Not verified or recorded in this workspace.
- **Live application:** Not deployed. Deployment is pending selection of a hosting target.

## Notes for the reviewer

The stack is React 18/Vite, FastAPI/Pydantic V2, SQLAlchemy, Alembic, and PostgreSQL.
No hosting provider was selected or deployment performed. Provider-neutral
production setup and migration instructions are in [`docs/deployment.md`](docs/deployment.md).
The demo database is seeded with `python -m scripts.seed_demo_data` (see
[`docs/deployment.md`](docs/deployment.md#public-demo-data)). The login screen lists the
demo accounts below and fills the form when one is clicked.

## Demo credentials

| Role | Email | Password | Locations |
|---|---|---|---|
| Manager | `manager@example.com` | `DemoManager#2026` | All locations |
| Staff | `staff@example.com` | `DemoStaff#2026` | Main Warehouse, Retail North |
| Staff | `staff.south@example.com` | `DemoStaff#2026` | Retail South |

The two staff accounts are assigned to different locations, so signing in as each
one shows that alerts, stock and movement permissions are limited to that staff
member's locations.

## Goal checklist

| # | Goal | Status | Notes |
|---|---|---|---|
| 1 | Accounts and roles | Done | JWT auth; manager/staff roles and manager-only administration. |
| 2 | Items | Done | Categories, archive/restore, reorder levels, and server-side item search. |
| 3 | Stock movements | Done | Receipt, issue, transfer, and adjustment with actor and location history. |
| 4 | Stock ledger | Done | On-hand is ledger-derived; movements are append-only and idempotent. |
| 5 | Location assignment | Done | Staff movement/read access is location-scoped; managers are organization-wide. |
| 6 | Finding items | Done | Server-side filtering, sorting, and pagination. |
| 7 | Bulk import/export | Done | Per-row CSV reports and ledger-derived stock export. |
| 8 | Dashboard | Done | KPIs, category/location summaries, activity and recent movements. |
| 9 | History | Done | Item audit timeline and immutable notes. |
| 10 | Low-stock alerts | Done | Per-item/location alerts, dismissal, recovery, and reappearance. |

## Phase 8 verification

- Backend suite: `cd backend && ./venv/bin/python -m pytest -q` — 37 passed, 0 failed. One Starlette/httpx deprecation warning remains.
- PostgreSQL integration: `cd backend && ./venv/bin/python -m pytest -q -m postgres` — 6 passed, 31 deselected. One Starlette/httpx deprecation warning remains.
- Migrations: fresh base-to-head, schema inspection (10 tables including Alembic metadata), `alembic check`, downgrade to base and re-upgrade passed. A database created from the previous committed migration history upgraded to current head; `alembic check` passed, existing sentinel data remained, and downgrade/re-upgrade passed. The old base migration's `upgrade()` was unchanged; its enum cleanup change affects downgrade only. No forward migration was needed.
- Frontend: `npm run lint` and `npm run build` passed.
- Chromium acceptance: the full browser run passed 45 assertions covering manager/staff login and permissions, location scoping, item/category/location create/read/update/deactivation, all movement types, ledger balances and immutability, CSV item/receipt imports and stock export, audit timeline/note, alert lifecycle and exact threshold, per-location alerts, archive/restore, dashboard/navigation counts, and CORS response header. A separate browser run passed 9 assertions for archive/restore count isolation and alert loading/empty/error/recovery states. Staff received expected 403 responses for unauthorized access. No unexpected API failures, failed requests, or uncaught page errors were observed. The imported CSV item correctly created an additional alert at its zero-stock second location; the browser assertions account for that alert.
- Production config checks: missing and repetitive signing keys rejected; a generated high-entropy key accepted. PostgreSQL/remote-host and exact HTTPS CORS requirements are covered by configuration tests.
- No host was selected and no deployment was performed.

## Remaining items

- Optional: location records use manager-controlled deactivation rather than a hard-delete endpoint, preserving historical references.
- Optional: ledger-derived balances are computed at request time and may need an indexed aggregate or carefully maintained cache at higher data volumes.
- Deployment, production database provisioning, and the first production manager remain pending selection of a hosting target.
