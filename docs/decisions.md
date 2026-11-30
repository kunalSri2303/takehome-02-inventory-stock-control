# Decisions

## Decision 1

- **Chose:** PostgreSQL with SQLAlchemy ORM and Alembic migrations
- **Rejected:** Raw SQL or a lighter ORM like Peewee; also considered SQLite for simplicity
- **Why:** PostgreSQL gives real constraints (CHECK, ENUM, RESTRICT foreign keys) that enforce data integrity at the database level. SQLAlchemy's declarative model mapping keeps the Python code close to the schema while supporting relationship loading and query building. Alembic autogenerate makes schema evolution reproducible. SQLite would have been simpler locally but doesn't support all the constraint types needed, and would need replacement before deployment.

## Decision 2

- **Chose:** Derived on-hand stock (always computed from stock_movements, never stored)
- **Rejected:** A `quantity_on_hand` column on items, updated on each movement
- **Why:** The assignment explicitly requires that on-hand quantity "is never stored or edited directly — it is always derived by summing its ledger entries." A stored column creates a reconciliation problem: if the column disagrees with the ledger, which is correct? Deriving it from movements makes the ledger the single source of truth. The performance cost of summing movements is acceptable at this scale; if it became a bottleneck, a materialized view or cached aggregate would solve it without changing the data model.

## Decision 3

- **Chose:** Separate `location_id`, `source_location_id`, and `destination_location_id` on stock_movements
- **Rejected:** A single `location_id` with sign-based quantity (positive = in, negative = out), or two rows per transfer
- **Why:** Receipts, issues, and adjustments happen at a single location. Transfers happen between two locations. Using three nullable columns makes the schema explicit about which fields apply to which movement type. Application-level validation (Phase 2) will enforce that receipts/issues/adjustments have `location_id` set while transfers have `source_location_id` and `destination_location_id` set. Two rows per transfer was rejected because the assignment says "a transfer moves stock … as a single indivisible operation."

## Decision 4

- **Chose:** Tailwind CSS v3 with PostCSS
- **Rejected:** Tailwind CSS v4 (initially installed)
- **Why:** Tailwind v4 changed its PostCSS integration to a separate `@tailwindcss/postcss` package, which requires ESM-only module loading that is incompatible with Vite 5 and Node 20 (CJS `require()` of ESM module errors). Downgrading to Tailwind v3, which uses the standard `tailwindcss` PostCSS plugin, resolved the build immediately with no functionality loss.
- **Later reversed:** Started with Tailwind v4 (the latest), hit the PostCSS/ESM incompatibility on first build, and switched to v3 within the same session.

## Decision 5

- **Chose:** `psycopg2-binary` driver (with explicit `postgresql+psycopg2://` dialect in the connection URL)
- **Rejected:** `psycopg` (v3) which is the new default for SQLAlchemy's `postgresql://` dialect
- **Why:** SQLAlchemy 2.1 changed the default `postgresql://` dialect to use `psycopg` (v3) instead of `psycopg2`. Since `psycopg2-binary` was already in requirements and is the more battle-tested driver, the connection URL was updated to `postgresql+psycopg2://` to explicitly select the driver. This avoids installing a second PostgreSQL adapter and keeps the dependency list minimal.
