# Schema

## Table-by-table: columns and types

### users
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| email | String(255) | Unique, Not Null, Indexed |
| hashed_password | String(255) | Not Null |
| full_name | String(255) | Not Null |
| role | Enum('manager', 'staff') | Not Null, Default 'staff', Indexed |
| is_active | Boolean | Not Null, Default true |
| created_at | DateTime(tz) | Not Null |
| updated_at | DateTime(tz) | Not Null |

### locations
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| name | String(100) | Unique, Not Null, Indexed |
| code | String(50) | Unique, Not Null, Indexed |
| description | Text | Nullable |
| is_active | Boolean | Not Null, Default true |
| created_at | DateTime(tz) | Not Null |
| updated_at | DateTime(tz) | Not Null |

### staff_location_assignments
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| user_id | Integer | FK → users.id (CASCADE), Not Null, Indexed |
| location_id | Integer | FK → locations.id (CASCADE), Not Null, Indexed |
| assigned_by_id | Integer | FK → users.id (SET NULL), Nullable |
| assigned_at | DateTime(tz) | Not Null |

Unique constraint: `(user_id, location_id)`

### categories
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| name | String(100) | Unique, Not Null, Indexed |
| description | Text | Nullable |
| created_at | DateTime(tz) | Not Null |
| updated_at | DateTime(tz) | Not Null |

### items
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| sku | String(100) | Unique, Not Null, Indexed |
| name | String(255) | Not Null, Indexed |
| description | Text | Nullable |
| unit_of_measure | String(50) | Not Null, Default 'units' |
| reorder_level | Numeric(12,2) | Not Null, Default 0, CHECK ≥ 0 |
| category_id | Integer | FK → categories.id (RESTRICT), Not Null, Indexed |
| is_archived | Boolean | Not Null, Default false, Indexed |
| created_at | DateTime(tz) | Not Null |
| updated_at | DateTime(tz) | Not Null |

Check constraint: `reorder_level >= 0`

### stock_movements
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| item_id | Integer | FK → items.id (RESTRICT), Not Null, Indexed |
| movement_type | Enum('receipt','issue','transfer','adjustment') | Not Null, Indexed |
| quantity | Numeric(12,2) | Not Null, CHECK > 0 |
| location_id | Integer | FK → locations.id (RESTRICT), Nullable, Indexed |
| source_location_id | Integer | FK → locations.id (RESTRICT), Nullable, Indexed |
| destination_location_id | Integer | FK → locations.id (RESTRICT), Nullable, Indexed |
| reason | Text | Nullable |
| user_id | Integer | FK → users.id (RESTRICT), Not Null, Indexed |
| created_at | DateTime(tz) | Not Null, Indexed |

Check constraint: `quantity > 0`
Composite indexes: `(item_id, created_at)`, `(location_id, created_at)`, `(movement_type, created_at)`

### item_audit_logs
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| item_id | Integer | FK → items.id (CASCADE), Not Null, Indexed |
| changed_by_id | Integer | FK → users.id (RESTRICT), Not Null, Indexed |
| action | String(50) | Not Null |
| field_name | String(100) | Nullable |
| old_value | Text | Nullable |
| new_value | Text | Nullable |
| created_at | DateTime(tz) | Not Null, Indexed |

Composite index: `(item_id, created_at)`

### item_notes
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| item_id | Integer | FK → items.id (CASCADE), Not Null, Indexed |
| author_id | Integer | FK → users.id (RESTRICT), Not Null, Indexed |
| note | Text | Not Null |
| created_at | DateTime(tz) | Not Null, Indexed |

Composite index: `(item_id, created_at)`

### alert_dismissals
| Column | Type | Constraints |
|--------|------|-------------|
| id | Integer | PK, autoincrement |
| item_id | Integer | FK → items.id (CASCADE), Not Null, Indexed |
| dismissed_by_id | Integer | FK → users.id (RESTRICT), Not Null, Indexed |
| dismissed_at | DateTime(tz) | Not Null |
| stock_level_at_dismissal | Numeric(12,2) | Nullable |
| reorder_level_at_dismissal | Numeric(12,2) | Nullable |
| is_active | Boolean | Not Null, Default true, Indexed |

Composite index: `(item_id, is_active)`

## Relationships

### One-to-many
- Category → Items (one category has many items)
- User → StockMovements (one user records many movements)
- User → ItemAuditLogs (one user creates many audit entries)
- User → ItemNotes (one user authors many notes)
- User → AlertDismissals (one user dismisses many alerts)
- Item → StockMovements (one item has many movements)
- Item → ItemAuditLogs (one item has many audit entries)
- Item → ItemNotes (one item has many notes)
- Item → AlertDismissals (one item has many dismissals)
- Location → StockMovements (one location appears on many movements)

### Many-to-many
- Users ↔ Locations (via `staff_location_assignments` join table with extra metadata: `assigned_by_id`, `assigned_at`)

## Constraints: database vs. application

### Enforced by the database
- Primary keys, foreign keys, unique constraints, not-null constraints
- `CHECK (quantity > 0)` on stock_movements — negative or zero movements are impossible
- `CHECK (reorder_level >= 0)` on items — reorder levels must be non-negative
- `UNIQUE (user_id, location_id)` on staff_location_assignments — prevents duplicate assignments
- `UNIQUE (email)` on users — no duplicate emails
- `UNIQUE (sku)` on items, `UNIQUE (name)` on categories, `UNIQUE (name)` and `UNIQUE (code)` on locations
- `ON DELETE RESTRICT` on stock_movements → items and users — prevents deleting items or users with movement history
- `ON DELETE CASCADE` on audit_logs/notes/alert_dismissals → items — cleaning up metadata when an item is deleted

### Enforced by application code (Phase 2+)
- Transfers require both source and destination locations (application validates the right fields are set per movement_type)
- Adjustments require a reason (application refuses to create an adjustment movement with a null reason)
- Transfers cannot drive a location's stock negative (application checks computed stock before creating the movement)
- Staff can only record movements at assigned locations (role-based authorization)
- Append-only semantics (no UPDATE or DELETE endpoints for stock_movements)

## Deliberate denormalization

None in Phase 1. On-hand stock is always derived by summing `stock_movements`, never stored directly. This is a core design rule from the assignment.

## What would break first at 100× the data

1. **On-hand stock computation** — currently requires a full scan of `stock_movements` for an item. At 100× data, this needs a materialized view or cached aggregate, refreshed on each movement.
2. **Item listing with on-hand quantities** — joining items with their computed stock across all locations is O(movements), not O(items). Would need periodic denormalization or a summary table.
3. **Dashboard aggregations** — "movements today" and "this week" queries scan `stock_movements` by `created_at`. The composite indexes (`item_id, created_at` etc.) help, but at scale, partial indexes or materialized views would be needed.
4. **Audit log timeline** — with many field changes per item, the `(item_id, created_at)` index keeps lookups fast, but rendering the full timeline could be slow for items with thousands of changes. Pagination is essential.
