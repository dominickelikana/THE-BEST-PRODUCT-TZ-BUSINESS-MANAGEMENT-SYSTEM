from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import string
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from .db import setting, write_audit


def now_text() -> str:
    return datetime.now().isoformat(timespec="seconds")


def validate_date(value: str, field: str, optional: bool = False) -> str | None:
    value=(value or "").strip()
    if not value and optional:
        return None
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must use YYYY-MM-DD format.") from exc
    return value


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt_hex, digest_hex = encoded.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        calculated = hash_password(password, bytes.fromhex(salt_hex)).split("$", 2)[2]
        return hmac.compare_digest(calculated, digest_hex)
    except (ValueError, TypeError):
        return False


def authenticate(con: sqlite3.Connection, username: str, password: str):
    user = con.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),)).fetchone()
    return user if user and verify_password(password, user["password_hash"]) else None


def change_password(con: sqlite3.Connection, user_id: int, password: str) -> None:
    if len(password) < 10:
        raise ValueError("Use at least 10 characters for the password.")
    con.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?", (hash_password(password), user_id))
    write_audit(con, user_id, "Password changed")
    con.commit()


def save_product(con: sqlite3.Connection, values: dict, product_id: int | None = None) -> int:
    name = values["name"].strip()
    sku = values["sku"].strip().upper()
    if not name or not sku:
        raise ValueError("Product name and SKU are required.")
    cost, price = int(values.get("cost_price", 0)), int(values.get("selling_price", 0))
    quantity, minimum = int(values.get("quantity", 0)), int(values.get("minimum_stock", 0))
    if min(cost, price, quantity, minimum) < 0:
        raise ValueError("Price, cost, and stock values cannot be negative.")
    if values.get("unit", "piece") not in {"bottle", "jar", "packet", "kilogram", "gram", "piece"}:
        raise ValueError("Select a supported base unit.")
    con.execute("BEGIN IMMEDIATE")
    try:
        if product_id:
            old = con.execute("SELECT quantity FROM products WHERE id=?", (product_id,)).fetchone()
            if not old:
                raise ValueError("The product no longer exists.")
            if quantity != old["quantity"]:
                raise ValueError("Use Inventory to change quantity so the movement history stays complete.")
            con.execute(
                "UPDATE products SET name=?,category_id=?,description=?,sku=?,packaging_size=?,unit=?,cost_price=?,"
                "selling_price=?,minimum_stock=?,supplier_id=?,image_path=?,perishable=?,active=? WHERE id=?",
                (name, values["category_id"], values.get("description", ""), sku,
                 values.get("packaging_size", ""), values.get("unit", "piece"), cost, price,
                 minimum, values.get("supplier_id") or None, values.get("image_path", ""),
                 int(values.get("perishable", False)), int(values.get("active", True)), product_id),
            )
            result = product_id
        else:
            cur = con.execute(
                "INSERT INTO products(name,category_id,description,sku,packaging_size,unit,cost_price,selling_price,"
                "quantity,minimum_stock,supplier_id,image_path,perishable,added_at,active) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (name, values["category_id"], values.get("description", ""), sku,
                 values.get("packaging_size", ""), values.get("unit", "piece"), cost, price,
                 0, minimum, values.get("supplier_id") or None, values.get("image_path", ""),
                 int(values.get("perishable", False)), now_text(), int(values.get("active", True))),
            )
            result = cur.lastrowid
            if quantity > 0:
                _receive_stock(con, result, quantity, cost, "Opening", "Opening stock", "", None, None)
        write_audit(con, values.get("user_id"), "Product saved", f"{sku} — {name}")
        con.commit()
        return result
    except Exception:
        con.rollback()
        raise


def deactivate_product(con: sqlite3.Connection, product_id: int, user_id: int) -> None:
    con.execute("UPDATE products SET active=0 WHERE id=?", (product_id,))
    write_audit(con, user_id, "Product deactivated", str(product_id))
    con.commit()


def _receive_stock(con, product_id, quantity, unit_cost, movement_type, reason, lot_code, expires_on, user_id, received_on=None, supplier_id=None):
    if quantity <= 0:
        raise ValueError("Enter a quantity greater than zero.")
    if int(unit_cost)<0:
        raise ValueError("Unit cost cannot be negative.")
    product = con.execute("SELECT id FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
    if not product:
        raise ValueError("Select an active product.")
    expires_on=validate_date(expires_on or "","Expiry date",optional=True)
    when = validate_date(received_on or date.today().isoformat(),"Stock received date")
    lot_cur = con.execute(
        "INSERT INTO stock_lots(product_id,lot_code,received_at,expires_on,quantity_received,quantity_remaining,"
        "unit_cost,source,supplier_id) VALUES(?,?,?,?,?,?,?,?,?)",
        (product_id, lot_code or f"LOT-{datetime.now():%Y%m%d%H%M%S}", when, expires_on or None,
         quantity, quantity, unit_cost, reason or movement_type, supplier_id or None),
    )
    con.execute("UPDATE products SET quantity=quantity+? WHERE id=?", (quantity, product_id))
    con.execute(
        "INSERT INTO stock_movements(product_id,lot_id,movement_type,quantity_delta,unit_cost,reason,reference,user_id,occurred_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (product_id, lot_cur.lastrowid, movement_type, quantity, unit_cost, reason, lot_code, user_id, now_text()),
    )


def receive_stock(con: sqlite3.Connection, product_id: int, quantity: int, unit_cost: int,
                  reason: str, expires_on: str, user_id: int, supplier_id: int | None = None) -> None:
    con.execute("BEGIN IMMEDIATE")
    try:
        _receive_stock(con, product_id, quantity, unit_cost, "Received", reason, "", expires_on, user_id, supplier_id=supplier_id)
        write_audit(con, user_id, "Stock received", f"product={product_id}, quantity={quantity}")
        con.commit()
    except Exception:
        con.rollback()
        raise


def adjust_stock(con: sqlite3.Connection, product_id: int, delta: int, reason: str, user_id: int, movement_type: str = "Adjustment") -> None:
    if delta == 0:
        raise ValueError("The adjustment cannot be zero.")
    if movement_type in {"Damaged","Expired","Write-off"} and delta>0:
        raise ValueError(f"{movement_type} movements must reduce stock.")
    con.execute("BEGIN IMMEDIATE")
    try:
        product = con.execute("SELECT quantity,cost_price FROM products WHERE id=?", (product_id,)).fetchone()
        if not product:
            raise ValueError("Select a product.")
        if delta > 0:
            _receive_stock(con, product_id, delta, product["cost_price"], movement_type, reason, "", "", user_id)
        else:
            _deduct_stock(con, product_id, -delta, movement_type, reason, "", user_id)
        write_audit(con, user_id, "Stock adjusted", f"product={product_id}, delta={delta}, {reason}")
        con.commit()
    except Exception:
        con.rollback()
        raise


def _deduct_stock(con, product_id, quantity, movement_type, reason, reference, user_id):
    product = con.execute("SELECT quantity,cost_price FROM products WHERE id=?", (product_id,)).fetchone()
    if not product or product["quantity"] < quantity:
        raise ValueError("There is not enough stock for that movement.")
    remainder = quantity
    total_cost=0
    sql="SELECT * FROM stock_lots WHERE product_id=? AND quantity_remaining>0"
    args=[product_id]
    if movement_type in {"Sold","Production input"}:
        sql+=" AND (expires_on IS NULL OR expires_on>=?)";args.append(date.today().isoformat())
    lots = con.execute(sql+" ORDER BY CASE WHEN expires_on IS NULL THEN 1 ELSE 0 END, expires_on, received_at, id",args).fetchall()
    for lot in lots:
        if remainder <= 0:
            break
        taken = min(remainder, lot["quantity_remaining"])
        con.execute("UPDATE stock_lots SET quantity_remaining=quantity_remaining-? WHERE id=?", (taken, lot["id"]))
        total_cost+=taken*lot["unit_cost"]
        con.execute(
            "INSERT INTO stock_movements(product_id,lot_id,movement_type,quantity_delta,unit_cost,reason,reference,user_id,occurred_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (product_id, lot["id"], movement_type, -taken, lot["unit_cost"], reason, reference, user_id, now_text()),
        )
        remainder -= taken
    if remainder:
        if movement_type in {"Sold","Production input"}:
            raise ValueError("There is not enough unexpired stock for that sale or production input.")
        raise ValueError("Stock lots do not match the product balance; run the integrity check.")
    con.execute("UPDATE products SET quantity=quantity-? WHERE id=?", (quantity, product_id))
    return total_cost


def record_production(con: sqlite3.Connection, values: dict) -> int:
    product_id = int(values["product_id"])
    qty = int(values["quantity"])
    if qty <= 0:
        raise ValueError("Production quantity must be greater than zero.")
    batch_code = values["batch_code"].strip() or f"JUICE-{datetime.now():%Y%m%d-%H%M%S}"
    produced_on=validate_date(values.get("produced_on",""),"Production date")
    expires_on=validate_date(values.get("expires_on",""),"Expiry date",optional=True)
    if expires_on and expires_on<produced_on:
        raise ValueError("Expiry date cannot be before the production date.")
    con.execute("BEGIN IMMEDIATE")
    try:
        product = con.execute(
            "SELECT p.*,c.name category,c.is_juice FROM products p JOIN categories c ON c.id=p.category_id WHERE p.id=? AND p.active=1",
            (product_id,),
        ).fetchone()
        if not product:
            raise ValueError("Select an active product.")
        if not product["is_juice"]:
            raise ValueError("Juice production batches can only be recorded for Homemade Juices products.")
        cost = int(values.get("unit_cost", product["cost_price"]))
        if cost<0:raise ValueError("Production cost per unit cannot be negative.")
        cur = con.execute(
            "INSERT INTO production_batches(product_id,batch_code,produced_on,expires_on,quantity,unit_cost,ingredient_notes,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (product_id,batch_code,produced_on,expires_on,qty,cost,
             values.get("ingredient_notes", ""),values.get("user_id"),now_text()),
        )
        # Optional ingredient tracking: one positive whole-unit amount per line,
        # written as SKU:quantity. Example: MANGO-ING-001:12
        input_rows = []
        for raw_line in values.get("ingredient_notes", "").splitlines():
            if ":" not in raw_line:
                continue
            sku, amount = raw_line.split(":", 1)
            sku = sku.strip().upper()
            if not sku:
                continue
            try:
                used = int(amount.strip())
            except ValueError as exc:
                raise ValueError(f"Ingredient quantity for {sku} must be a whole number.") from exc
            ingredient = con.execute("SELECT id,name FROM products WHERE upper(sku)=? AND active=1", (sku,)).fetchone()
            if not ingredient:
                raise ValueError(f"Ingredient SKU {sku} was not found in active products.")
            if ingredient["id"] == product_id:
                raise ValueError("A finished juice cannot be used as its own ingredient.")
            if used <= 0:
                raise ValueError(f"Ingredient quantity for {sku} must be greater than zero.")
            input_rows.append((ingredient["id"], sku, used))
        for ingredient_id, sku, used in input_rows:
            _deduct_stock(con, ingredient_id, used, "Production input", f"Used in batch {batch_code}", batch_code, values.get("user_id"))
            con.execute("INSERT INTO production_inputs(batch_id,ingredient_product_id,quantity_used) VALUES(?,?,?)", (cur.lastrowid, ingredient_id, used))
        _receive_stock(con, product_id, qty, cost, "Produced", "Juice production", batch_code, expires_on, values.get("user_id"), produced_on)
        write_audit(con, values.get("user_id"), "Juice batch recorded", f"{batch_code}; qty={qty}")
        con.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError as exc:
        con.rollback()
        raise ValueError("That batch number is already in use.") from exc
    except Exception:
        con.rollback()
        raise


def complete_sale(con: sqlite3.Connection, items: Iterable[dict], discount: int, payment: str,
                  user_id: int, customer_id: int | None = None) -> tuple[int, str, int]:
    items = list(items)
    if not items:
        raise ValueError("Add at least one product to the sale.")
    if payment not in {"Cash", "Mobile money", "Bank", "Other"}:
        raise ValueError("Select a payment method.")
    receipt = f"TBP-{datetime.now():%Y%m%d-%H%M%S}-{os.urandom(2).hex().upper()}"
    con.execute("BEGIN IMMEDIATE")
    try:
        subtotal = 0
        snapshots = []
        for line in items:
            qty = int(line["quantity"])
            product = con.execute("SELECT * FROM products WHERE id=? AND active=1", (line["product_id"],)).fetchone()
            if not product:
                raise ValueError("A selected product is no longer active.")
            if qty <= 0:
                raise ValueError("Sale quantities must be greater than zero.")
            if product["quantity"] < qty:
                raise ValueError(f"Not enough stock for {product['name']} ({product['quantity']} available).")
            line_total = product["selling_price"] * qty
            subtotal += line_total
            snapshots.append((product, qty, line_total))
        discount = int(discount)
        if discount < 0 or discount > subtotal:
            raise ValueError("Discount must be between zero and the sale subtotal.")
        discount_shares=[(discount*line_total//subtotal if subtotal else 0) for _,_,line_total in snapshots]
        remaining_discount=discount-sum(discount_shares)
        for i in range(remaining_discount):discount_shares[i]+=1
        cur = con.execute(
            "INSERT INTO sales(receipt_no,customer_id,subtotal,discount,total,payment_method,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (receipt,customer_id,subtotal,discount,subtotal-discount,payment,user_id,now_text()),
        )
        sale_id = cur.lastrowid
        for (product, qty, line_total),line_discount in zip(snapshots,discount_shares):
            line_cost=_deduct_stock(con,product["id"],qty,"Sold",f"Sale {receipt}",receipt,user_id)
            con.execute(
                "INSERT INTO sale_items(sale_id,product_id,product_name,sku,packaging_size,unit,quantity,unit_price,unit_cost,line_total,line_cost,line_discount) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (sale_id,product["id"],product["name"],product["sku"],product["packaging_size"],product["unit"],
                 qty,product["selling_price"],round(line_cost/qty),line_total,line_cost,line_discount),
            )
        write_audit(con, user_id, "Sale completed", f"{receipt}; total={subtotal-discount}")
        con.commit()
        return sale_id, receipt, subtotal - discount
    except Exception:
        con.rollback()
        raise


def add_expense(con: sqlite3.Connection, values: dict) -> int:
    amount = int(values["amount"])
    if amount <= 0:
        raise ValueError("Expense amount must be greater than zero.")
    occurred_on=validate_date(values.get("occurred_on",""),"Expense date")
    if not values.get("description","").strip():
        raise ValueError("Enter an expense description.")
    cur = con.execute(
        "INSERT INTO expenses(category,description,amount,payment_method,occurred_on,supplier_id,user_id,created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (values["category"], values["description"].strip(), amount, values.get("payment_method", "Cash"),
         occurred_on, values.get("supplier_id") or None, values.get("user_id"), now_text()),
    )
    write_audit(con, values.get("user_id"), "Expense recorded", f"{values['category']}; amount={amount}")
    con.commit()
    return cur.lastrowid


def save_contact(con: sqlite3.Connection, table: str, values: dict, contact_id: int | None = None) -> int:
    if table not in {"suppliers", "customers"}:
        raise ValueError("Unsupported contact type.")
    name = values["name"].strip()
    if not name:
        raise ValueError("Name is required.")
    params = (name, values.get("phone", ""), values.get("email", ""), values.get("address", ""), values.get("notes", ""))
    if contact_id:
        con.execute(f"UPDATE {table} SET name=?,phone=?,email=?,address=?,notes=? WHERE id=?", params + (contact_id,))
        result = contact_id
    else:
        cur = con.execute(f"INSERT INTO {table}(name,phone,email,address,notes,created_at) VALUES(?,?,?,?,?,?)", params + (now_text(),))
        result = cur.lastrowid
    write_audit(con, values.get("user_id"), f"{table.title()} saved", name)
    con.commit()
    return result


def save_user(con: sqlite3.Connection, values: dict, user_id: int | None = None) -> int:
    username = values["username"].strip()
    name = values["full_name"].strip()
    if not username or not name:
        raise ValueError("Username and full name are required.")
    if values["role"] not in {"admin", "manager", "cashier"}:
        raise ValueError("Select a valid role.")
    if user_id:
        existing=con.execute("SELECT role,active FROM users WHERE id=?",(user_id,)).fetchone()
        if not existing:raise ValueError("This user no longer exists.")
        if user_id==values.get("user_id") and not values.get("active",True):raise ValueError("You cannot disable your own signed-in account.")
        if existing["role"]=="admin" and existing["active"] and (values["role"]!="admin" or not values.get("active",True)):
            admins=con.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id<>?",(user_id,)).fetchone()[0]
            if not admins:raise ValueError("At least one active administrator must remain.")
        con.execute("UPDATE users SET username=?,full_name=?,role=?,active=? WHERE id=?",
                    (username,name,values["role"],int(values.get("active", True)),user_id))
        if values.get("password"):
            if len(values["password"]) < 10:
                raise ValueError("Use at least 10 characters for the password.")
            con.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE id=?", (hash_password(values["password"]), user_id))
        result = user_id
    else:
        if len(values.get("password", "")) < 10:
            raise ValueError("Use at least 10 characters for the password.")
        cur = con.execute(
            "INSERT INTO users(username,full_name,password_hash,role,active,must_change_password,created_at) VALUES(?,?,?,?,?,1,?)",
            (username,name,hash_password(values["password"]),values["role"],int(values.get("active", True)),now_text()),
        )
        result = cur.lastrowid
    write_audit(con, values.get("user_id"), "User saved", f"{username}; role={values['role']}")
    con.commit()
    return result


def save_settings(con: sqlite3.Connection, values: dict, user_id: int) -> None:
    con.executemany("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    [(key, str(value)) for key, value in values.items()])
    write_audit(con, user_id, "Business settings updated")
    con.commit()


def stock_state(product) -> str:
    if product["quantity"] <= 0:
        return "OUT"
    if product["quantity"] <= product["minimum_stock"]:
        return "LOW"
    return "OK"


def dashboard_data(con: sqlite3.Connection) -> dict:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    def sales_sum(start=None):
        if start:
            return con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE status='completed' AND date(created_at)>=?", (start.isoformat(),)).fetchone()[0]
        return con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE status='completed'").fetchone()[0]
    revenue = sales_sum()
    cogs = con.execute("SELECT COALESCE(SUM(CASE WHEN si.line_cost>0 THEN si.line_cost ELSE si.quantity*si.unit_cost END),0) FROM sale_items si JOIN sales s ON s.id=si.sale_id WHERE s.status='completed'").fetchone()[0]
    expenses = con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses").fetchone()[0]
    products = con.execute("SELECT COUNT(*) FROM products WHERE active=1").fetchone()[0]
    low = con.execute("SELECT COUNT(*) FROM products WHERE active=1 AND quantity>0 AND quantity<=minimum_stock").fetchone()[0]
    out = con.execute("SELECT COUNT(*) FROM products WHERE active=1 AND quantity<=0").fetchone()[0]
    try: expiry_days=max(0,int(setting(con,"low_stock_days","30")))
    except ValueError: expiry_days=30
    expiring = con.execute("SELECT COUNT(*) FROM stock_lots WHERE quantity_remaining>0 AND expires_on BETWEEN ? AND ?",
                           (today.isoformat(),(today+timedelta(days=expiry_days)).isoformat())).fetchone()[0]
    today_series = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        amount = con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE status='completed' AND date(created_at)=?", (day.isoformat(),)).fetchone()[0]
        today_series.append((day.strftime("%a"), amount))
    monthly_series = []
    for offset in range(5, -1, -1):
        idx=today.year*12+today.month-1-offset
        year,month=divmod(idx,12);month+=1
        first=date(year,month,1)
        last=date(year+int(month==12),1 if month==12 else month+1,1)
        amount = con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE status='completed' AND date(created_at)>=? AND date(created_at)<?", (first.isoformat(),last.isoformat())).fetchone()[0]
        expense_amount=con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE occurred_on>=? AND occurred_on<?",(first.isoformat(),last.isoformat())).fetchone()[0]
        monthly_series.append((first.strftime("%b %y"), amount, expense_amount))
    categories = con.execute(
        "SELECT c.name, COALESCE(SUM(si.line_total),0) amount FROM sale_items si JOIN sales s ON s.id=si.sale_id "
        "JOIN products p ON p.id=si.product_id JOIN categories c ON c.id=p.category_id "
        "WHERE s.status='completed' GROUP BY c.id ORDER BY amount DESC"
    ).fetchall()
    best = con.execute("SELECT product_name,SUM(quantity) qty FROM sale_items GROUP BY product_name ORDER BY qty DESC LIMIT 5").fetchall()
    recent = con.execute("SELECT id,receipt_no,total,payment_method,created_at FROM sales ORDER BY id DESC LIMIT 8").fetchall()
    return {
        "today": sales_sum(today), "week": sales_sum(monday), "month": sales_sum(month_start),
        "revenue": revenue, "gross": revenue-cogs, "expenses": expenses, "net": revenue-cogs-expenses,
        "products": products, "low": low, "out": out, "expiring": expiring,
        "daily": today_series, "monthly": monthly_series, "categories": categories,
        "best": best, "recent": recent,
    }


def advisor_messages(con: sqlite3.Connection) -> list[str]:
    msgs: list[str] = []
    for p in con.execute("SELECT name,quantity,minimum_stock FROM products WHERE active=1 AND quantity<=minimum_stock ORDER BY quantity,name"):
        if p["quantity"] <= 0:
            msgs.append(f"{p['name']} is out of stock. Record a receipt or production batch before selling it.")
        else:
            msgs.append(f"{p['name']} has {p['quantity']} remaining, at or below its minimum of {p['minimum_stock']}.")
    expired=con.execute(
        "SELECT p.name,l.lot_code,l.expires_on,l.quantity_remaining FROM stock_lots l JOIN products p ON p.id=l.product_id "
        "WHERE l.quantity_remaining>0 AND l.expires_on<? ORDER BY l.expires_on LIMIT 10",(date.today().isoformat(),)
    ).fetchall()
    for lot in expired:
        msgs.append(f"{lot['name']} batch {lot['lot_code']} expired on {lot['expires_on']} and still has {lot['quantity_remaining']} remaining. Review and record a write-off.")
    try: expiry_days=max(0,int(setting(con,"low_stock_days","30")))
    except ValueError: expiry_days=30
    soon = con.execute(
        "SELECT p.name,l.lot_code,l.expires_on,l.quantity_remaining FROM stock_lots l JOIN products p ON p.id=l.product_id "
        "WHERE l.quantity_remaining>0 AND l.expires_on BETWEEN ? AND ? ORDER BY l.expires_on LIMIT 10",
        (date.today().isoformat(), (date.today()+timedelta(days=expiry_days)).isoformat()),
    ).fetchall()
    for lot in soon:
        msgs.append(f"{lot['name']} batch {lot['lot_code']} has {lot['quantity_remaining']} remaining and expires {lot['expires_on']}.")
    best = con.execute(
        "SELECT product_name,SUM(quantity) qty FROM sale_items si JOIN sales s ON s.id=si.sale_id "
        "WHERE date(s.created_at)>=date('now','localtime','-30 day') GROUP BY product_name ORDER BY qty DESC LIMIT 1"
    ).fetchone()
    if best:
        msgs.append(f"{best['product_name']} sold {best['qty']} units in the last 30 days; compare with your production capacity before changing output.")
    current_start = date.today().replace(day=1)
    prev_end = current_start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    prev_last_day=(date(prev_start.year+int(prev_start.month==12),1 if prev_start.month==12 else prev_start.month+1,1)-timedelta(days=1)).day
    prev_cutoff=date(prev_start.year,prev_start.month,min(date.today().day,prev_last_day))
    cur_revenue = con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE date(created_at)>=? AND date(created_at)<=?", (current_start.isoformat(),date.today().isoformat())).fetchone()[0]
    prev_revenue = con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE date(created_at)>=? AND date(created_at)<=?", (prev_start.isoformat(),prev_cutoff.isoformat())).fetchone()[0]
    if prev_revenue > 0:
        delta = cur_revenue - prev_revenue
        if delta > 0:
            msgs.append(f"Month-to-date sales are TSh {delta:,} above last month's total for the same calendar-month window (TSh {cur_revenue:,} vs TSh {prev_revenue:,}).")
        elif delta < 0:
            msgs.append(f"Month-to-date sales are TSh {abs(delta):,} below last month's total (TSh {cur_revenue:,} vs TSh {prev_revenue:,}).")
    if not msgs:
        msgs.append("No stock or expiry alerts are currently supported by the recorded data. Add sales and expenses to unlock more comparisons.")
    return msgs


def stock_rows(con):
    return con.execute(
        "SELECT p.*,c.name category,s.name supplier FROM products p JOIN categories c ON c.id=p.category_id "
        "LEFT JOIN suppliers s ON s.id=p.supplier_id WHERE p.active=1 ORDER BY c.name,p.name"
    ).fetchall()


def sales_report_rows(con, start: str, end: str, category_id: int | None = None):
    query = "SELECT s.receipt_no,s.created_at,s.payment_method,s.subtotal,s.discount,s.total,si.product_name,si.sku,si.packaging_size,si.quantity,si.unit_price,si.unit_cost,si.line_total,si.line_cost,si.line_discount FROM sales s JOIN sale_items si ON si.sale_id=s.id LEFT JOIN products p ON p.id=si.product_id WHERE date(s.created_at) BETWEEN ? AND ?"
    args: list = [start, end]
    if category_id:
        query += " AND p.category_id=?"
        args.append(category_id)
    return con.execute(query + " ORDER BY s.created_at DESC, s.id DESC", args).fetchall()


def integrity_report(con: sqlite3.Connection) -> list[str]:
    result = [r[0] for r in con.execute("PRAGMA integrity_check")]
    mismatch = con.execute(
        "SELECT p.sku,p.quantity,COALESCE(SUM(l.quantity_remaining),0) lots FROM products p "
        "LEFT JOIN stock_lots l ON l.product_id=p.id GROUP BY p.id HAVING p.quantity<>lots"
    ).fetchall()
    result.extend(f"Stock mismatch {r['sku']}: product={r['quantity']}, lots={r['lots']}" for r in mismatch)
    return result
