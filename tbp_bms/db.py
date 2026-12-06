from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'cashier',
    active INTEGER NOT NULL DEFAULT 1, must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1,
    is_juice INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category_id INTEGER NOT NULL REFERENCES categories(id),
    description TEXT NOT NULL DEFAULT '', sku TEXT NOT NULL UNIQUE, packaging_size TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT 'piece', cost_price INTEGER NOT NULL DEFAULT 0,
    selling_price INTEGER NOT NULL DEFAULT 0, quantity INTEGER NOT NULL DEFAULT 0,
    minimum_stock INTEGER NOT NULL DEFAULT 0, supplier_id INTEGER REFERENCES suppliers(id),
    image_path TEXT NOT NULL DEFAULT '', perishable INTEGER NOT NULL DEFAULT 0,
    added_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS stock_lots (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    lot_code TEXT NOT NULL DEFAULT '', received_at TEXT NOT NULL, expires_on TEXT,
    quantity_received INTEGER NOT NULL, quantity_remaining INTEGER NOT NULL,
    unit_cost INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'Opening stock',
    supplier_id INTEGER REFERENCES suppliers(id),
    CHECK(quantity_received >= 0), CHECK(quantity_remaining >= 0)
);
CREATE INDEX IF NOT EXISTS idx_lots_product_expiry ON stock_lots(product_id, expires_on, received_at);
CREATE TABLE IF NOT EXISTS production_batches (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    batch_code TEXT NOT NULL UNIQUE, produced_on TEXT NOT NULL, expires_on TEXT,
    quantity INTEGER NOT NULL, unit_cost INTEGER NOT NULL DEFAULT 0,
    ingredient_notes TEXT NOT NULL DEFAULT '', created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS production_inputs (
    id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL REFERENCES production_batches(id),
    ingredient_product_id INTEGER NOT NULL REFERENCES products(id), quantity_used INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    lot_id INTEGER REFERENCES stock_lots(id), movement_type TEXT NOT NULL,
    quantity_delta INTEGER NOT NULL, unit_cost INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '', reference TEXT NOT NULL DEFAULT '',
    user_id INTEGER REFERENCES users(id), occurred_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_movements_date ON stock_movements(occurred_at);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY, receipt_no TEXT NOT NULL UNIQUE, customer_id INTEGER REFERENCES customers(id),
    subtotal INTEGER NOT NULL, discount INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL,
    payment_method TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'completed',
    created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id),
    product_id INTEGER REFERENCES products(id), product_name TEXT NOT NULL, sku TEXT NOT NULL,
    packaging_size TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT 'piece',
    quantity INTEGER NOT NULL, unit_price INTEGER NOT NULL, unit_cost INTEGER NOT NULL,
    line_total INTEGER NOT NULL, line_cost INTEGER NOT NULL DEFAULT 0,
    line_discount INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY, category TEXT NOT NULL, description TEXT NOT NULL,
    amount INTEGER NOT NULL, payment_method TEXT NOT NULL DEFAULT 'Cash',
    occurred_on TEXT NOT NULL, supplier_id INTEGER REFERENCES suppliers(id),
    user_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '', occurred_at TEXT NOT NULL
);
"""


DEFAULT_CATEGORIES = (
    "Homemade Juices", "Honey", "Simos", "Chia Seeds",
)

SAMPLE_PRODUCTS = (
    ("Passion Fruit Juice", "JUICE-PAS-300", "300 ml bottle", "bottle", 900, 1800, 18, 6, 1),
    ("Mango Juice", "JUICE-MAN-500", "500 ml bottle", "bottle", 1200, 2500, 14, 5, 1),
    ("Natural Honey", "HONE-250", "250 g jar", "jar", 3500, 6000, 10, 4, 1),
    ("Simos", "SIMOS-100", "100 g packet", "packet", 1800, 3500, 8, 3, 0),
    ("Chia Seeds", "CHIA-250", "250 g packet", "packet", 2800, 5000, 12, 4, 0),
)


def connect(path: str | Path) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA busy_timeout = 15000")
    return con


def init_db(con: sqlite3.Connection, password_hash: str) -> None:
    con.executescript(SCHEMA)
    sale_item_columns={r["name"] for r in con.execute("PRAGMA table_info(sale_items)")}
    if "line_cost" not in sale_item_columns:
        con.execute("ALTER TABLE sale_items ADD COLUMN line_cost INTEGER NOT NULL DEFAULT 0")
    if "line_discount" not in sale_item_columns:
        con.execute("ALTER TABLE sale_items ADD COLUMN line_discount INTEGER NOT NULL DEFAULT 0")
        for sale in con.execute("SELECT id,subtotal,discount FROM sales WHERE discount>0").fetchall():
            lines=con.execute("SELECT id,line_total FROM sale_items WHERE sale_id=? ORDER BY id",(sale["id"],)).fetchall()
            if not lines or sale["subtotal"]<=0:continue
            shares=[sale["discount"]*line["line_total"]//sale["subtotal"] for line in lines]
            remainder=sale["discount"]-sum(shares)
            for i in range(remainder):shares[i]+=1
            con.executemany("UPDATE sale_items SET line_discount=? WHERE id=?",[(share,line["id"]) for share,line in zip(shares,lines)])
    lot_columns={r["name"] for r in con.execute("PRAGMA table_info(stock_lots)")}
    if "supplier_id" not in lot_columns:
        con.execute("ALTER TABLE stock_lots ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)")
    category_columns={r["name"] for r in con.execute("PRAGMA table_info(categories)")}
    if "is_juice" not in category_columns:
        con.execute("ALTER TABLE categories ADD COLUMN is_juice INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE categories SET is_juice=1 WHERE name='Homemade Juices'")
    now = datetime.now().isoformat(timespec="seconds")
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        con.execute(
            "INSERT INTO users(username, full_name, password_hash, role, must_change_password, created_at) "
            "VALUES('admin', 'Business Owner', ?, 'admin', 1, ?)",
            (password_hash, now),
        )
    for key, value in {
        "company_name": "THE BEST PRODUCT TZ", "phone": "", "email": "",
        "address": "", "currency": "TSh", "receipt_footer": "Thank you for choosing local and natural.",
        "low_stock_days": "30", "theme": "Green",
    }.items():
        con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
    for category in DEFAULT_CATEGORIES:
        con.execute("INSERT OR IGNORE INTO categories(name,is_juice) VALUES(?,?)", (category,int(category=="Homemade Juices")))
    # The starter catalog is useful for learning the workflows. It contains no
    # fictitious sales, expenses, or production history.
    if con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        category_ids = {r["name"]: r["id"] for r in con.execute("SELECT id, name FROM categories")}
        now_date = date.today().isoformat()
        juice = category_ids["Homemade Juices"]
        honey = category_ids["Honey"]
        simos = category_ids["Simos"]
        chia = category_ids["Chia Seeds"]
        for i, product in enumerate(SAMPLE_PRODUCTS):
            name, sku, pack, unit, cost, price, qty, minimum, perishable = product
            category_id = juice if sku.startswith("JUICE") else honey if sku.startswith("HONE") else simos if sku.startswith("SIMOS") else chia
            cur = con.execute(
                "INSERT INTO products(name, category_id, sku, packaging_size, unit, cost_price, selling_price, "
                "quantity, minimum_stock, perishable, added_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (name, category_id, sku, pack, unit, cost, price, qty, minimum, perishable, now),
            )
            lot_code = f"START-{now_date.replace('-', '')}-{i + 1:02d}"
            lot = con.execute(
                "INSERT INTO stock_lots(product_id, lot_code, received_at, expires_on, quantity_received, "
                "quantity_remaining, unit_cost, source) VALUES(?,?,?,?,?,?,?,?)",
                (cur.lastrowid, lot_code, now_date, None, qty, qty, cost, "Sample catalog opening stock"),
            )
            con.execute(
                "INSERT INTO stock_movements(product_id, lot_id, movement_type, quantity_delta, unit_cost, "
                "reason, reference, occurred_at) VALUES(?,?,?,?,?,?,?,?)",
                (cur.lastrowid, lot.lastrowid, "Opening", qty, cost, "Starter sample stock", lot_code, now),
            )
    con.execute("PRAGMA user_version = 5")
    con.commit()


def setting(con: sqlite3.Connection, key: str, default: str = "") -> str:
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def write_audit(con: sqlite3.Connection, user_id: int | None, action: str, details: str = "") -> None:
    con.execute(
        "INSERT INTO audit_log(user_id, action, details, occurred_at) VALUES(?,?,?,?)",
        (user_id, action, details, datetime.now().isoformat(timespec="seconds")),
    )
