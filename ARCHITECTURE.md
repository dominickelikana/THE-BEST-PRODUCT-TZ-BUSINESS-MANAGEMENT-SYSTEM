# TBP-BMS architecture and operating assumptions

## Phase 1 — requirements and software architecture

TBP-BMS is a single-user, local-first Windows desktop application. The owner can
run it without a network connection. The desktop interface, business rules,
reports, images, and SQLite database all live on the PC. This first build uses
Python's built-in Tkinter desktop toolkit because it is available in the target
workspace; business logic is kept separate from the interface so the toolkit
can be replaced without changing records or calculations.

### Layers

1. **Presentation** — Tkinter/ttk screens; no SQL in widgets.
2. **Business services** — validated product, sale, inventory, production,
   expense, user, and reporting operations.
3. **Persistence** — SQLite transactions, foreign keys, WAL, and schema version.
4. **Local files** — copied product images and dated database backups.
5. **Packaging** — a Windows build script/spec and an offline installation guide.

### Source layout

- `tbp_bms/db.py`: schema, migrations, seed catalog, queries, transaction helpers.
- `tbp_bms/services.py`: business operations and calculations.
- `tbp_bms/exports.py`: PDF and Excel-compatible exports.
- `tbp_bms/ui.py`: navigation and desktop workflows.
- `tbp_bms/__main__.py`: startup and local data directory.
- `build_windows.bat`, `TBP-BMS.spec`: Windows executable build.

### Data and accounting rules

- Money is stored as integer TSh, avoiding floating-point currency errors.
- Stock is tracked in a product's stated base unit (bottle, jar, packet, kg,
  g, or piece); different package sizes are separate product variants.
- Each stock movement is append-only and records its reason, quantity, user,
  date, and optional production batch or sale reference.
- Sales and their lines are committed atomically. A completed sale snapshots
  product name, unit price, allocated discount, and the cost of the stock lots
  consumed, and reduces inventory in the same transaction. A sale is not
  permitted to overdraw unexpired stock.
- Production batches add finished goods and retain batch code, production and
  expiry dates, quantity, total cost, and ingredient notes. Stock removal for
  sale uses earliest-expiry-first when batch stock is available.
- Gross profit is sales net of allocated discounts less the recorded lot cost
  of goods sold. Net profit is gross profit less recorded operating expenses.
- Product-level minimum stock drives green/yellow/red stock states. Expiry is
  recorded per production batch or stock receipt, rather than assumed for all
  products.
- Example products are clearly named sample catalog entries. No fictitious
  sales or expenses are seeded, so reports never imply that sample trading took
  place.
- The first-run administrator is `admin` / `change-me-123`; the app requires a
  password change before other work. Passwords are stored as PBKDF2 hashes.

### Deliberate first-release scope

The system supports an administrator and role-based cashier/manager accounts,
cash/mobile money/bank/other payments, local image upload, local backup and
restore, sales and stock reports, and rules-based advisor messages. This is an
operational small-business ledger, not a tax filing or accounting standard
package. Printed receipts and report exports show recorded data only; estimated
profitability is labeled accordingly.

## Phase 2 — database design

SQLite tables include `users`, `settings`, `categories`, `suppliers`,
`customers`, `products`, `stock_movements`, `production_batches`, `sales`,
`sale_items`, and `expenses`. Product/category references are explicit. Sale
lines and movement history preserve snapshots and auditability when catalog
details later change. Database schema revisions are tracked with
`PRAGMA user_version`.
