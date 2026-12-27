"""Admin-only protected REST API handlers for all 11 FashionZone 04 Admin modules."""
from __future__ import annotations

import base64
import csv
import io
import json
import secrets
from pathlib import Path

from API.public_routes import _enrich_product, _serialize_order
from API.validation import (
    ValidationError,
    clean_bool,
    clean_email,
    clean_float,
    clean_hex,
    clean_int,
    clean_str,
    safe_url,
    slugify,
)
from Authentication.middleware import extract_bearer_token, login_limiter
from Authentication.security import create_admin_session, hash_password, revoke_admin_session, verify_password
from Backend import email_service
from Backend.config import Settings, UPLOADS_DIR
from Database.backup import create_backup
from Database.db import db_session, rows_to_list
from Shipping import shiprocket_service

ALLOWED_ORDER_STATUSES = ("placed", "confirmed", "processing", "shipped", "delivered", "cancelled")
ALLOWED_PAYMENT_STATUSES = ("pending", "paid", "failed", "refunded")


def _unique_slug(conn, table: str, desired: str, exclude_id: int | None = None) -> str:
    base = slugify(desired)
    candidate = base
    suffix = 2
    while True:
        if exclude_id is not None:
            row = conn.execute(f"SELECT id FROM {table} WHERE slug = ? AND id != ?", (candidate, exclude_id)).fetchone()
        else:
            row = conn.execute(f"SELECT id FROM {table} WHERE slug = ?", (candidate,)).fetchone()
        if not row:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


# -------------------- Auth --------------------

def handle_admin_login(body: dict, headers, client_ip: str) -> tuple[int, dict, dict]:
    email = clean_str(body.get("email"), "Email", required=True, max_len=160).lower()
    password = clean_str(body.get("password"), "Password", required=True, max_len=200)
    limit_key = f"{client_ip}:{email}"

    blocked, retry_after = login_limiter.is_blocked(limit_key)
    if blocked:
        return 429, {"error": f"Too many failed login attempts. Try again in {retry_after} seconds."}, {}

    with db_session() as conn:
        admin = conn.execute(
            "SELECT * FROM admins WHERE LOWER(email) = ? AND is_active = 1", (email,)
        ).fetchone()

    if not admin or not verify_password(password, admin["password_hash"]):
        login_limiter.record_failure(limit_key)
        return 401, {"error": "Invalid admin email or password."}, {}

    login_limiter.clear(limit_key)
    token, expires_at = create_admin_session(
        int(admin["id"]),
        user_agent=headers.get("User-Agent", ""),
        ip_address=client_ip,
    )
    cookie_val = f"fz04_admin_token={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={Settings.SESSION_TTL_HOURS * 3600}"
    if Settings.APP_ENV == "production":
        cookie_val += "; Secure"
    return 200, {
        "token": token,
        "expires_at": expires_at,
        "admin": {
            "id": admin["id"],
            "name": admin["name"],
            "email": admin["email"],
            "role": admin["role"],
        },
    }, {"Set-Cookie": cookie_val}


def handle_admin_logout(headers) -> tuple[int, dict, dict]:
    token = extract_bearer_token(headers)
    revoke_admin_session(token)
    return 200, {"message": "Logged out safely."}, {
        "Set-Cookie": "fz04_admin_token=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
    }


def handle_admin_me(admin: dict) -> tuple[int, dict]:
    return 200, {"admin": admin, "integrations": Settings.integrations_status()}


def handle_update_admin_account(admin: dict, body: dict) -> tuple[int, dict]:
    current_password = clean_str(body.get("current_password"), "Current Password", required=True, max_len=200)
    new_name = clean_str(body.get("name", admin.get("name", "")), "Admin Name", required=True, max_len=120)
    new_email = clean_email(body.get("email", admin.get("email", "")), required=True).lower()
    new_password = str(body.get("new_password") or "")
    confirm_password = str(body.get("confirm_password") or "")

    if new_password:
        if len(new_password) < 8:
            return 400, {"error": "New password must be at least 8 characters long."}
        if confirm_password and new_password != confirm_password:
            return 400, {"error": "New password and confirm password do not match."}

    with db_session() as conn:
        row = conn.execute("SELECT * FROM admins WHERE id = ?", (int(admin["id"]),)).fetchone()
        if not row:
            return 404, {"error": "Admin account not found."}
        if not verify_password(current_password, row["password_hash"]):
            return 401, {"error": "Current password is incorrect."}

        dup = conn.execute(
            "SELECT id FROM admins WHERE LOWER(email) = ? AND id != ?",
            (new_email, int(admin["id"])),
        ).fetchone()
        if dup:
            return 400, {"error": "Another admin account already uses this email."}

        if new_password:
            pw_hash = hash_password(new_password)
            conn.execute(
                "UPDATE admins SET name = ?, email = ?, password_hash = ? WHERE id = ?",
                (new_name, new_email, pw_hash, int(admin["id"])),
            )
        else:
            conn.execute(
                "UPDATE admins SET name = ?, email = ? WHERE id = ?",
                (new_name, new_email, int(admin["id"])),
            )

        updated = conn.execute(
            "SELECT id, name, email, role FROM admins WHERE id = ?", (int(admin["id"]),)
        ).fetchone()

    return 200, {
        "admin": dict(updated),
        "password_changed": bool(new_password),
        "message": "Admin account updated successfully.",
    }


# -------------------- 1. Dashboard --------------------

def handle_dashboard() -> tuple[int, dict]:
    with db_session() as conn:
        revenue_row = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS total_revenue,
                   COUNT(*) AS total_orders
            FROM orders WHERE order_status != 'cancelled'
            """
        ).fetchone()
        today_row = conn.execute(
            """
            SELECT COALESCE(SUM(total_amount), 0) AS today_revenue,
                   COUNT(*) AS today_orders
            FROM orders WHERE order_status != 'cancelled' AND date(created_at) = date('now')
            """
        ).fetchone()
        pending_orders = conn.execute(
            "SELECT COUNT(*) AS cnt FROM orders WHERE order_status IN ('placed', 'confirmed', 'processing')"
        ).fetchone()["cnt"]
        total_products = conn.execute("SELECT COUNT(*) AS cnt FROM products WHERE is_active = 1").fetchone()["cnt"]
        total_variants = conn.execute("SELECT COUNT(*) AS cnt FROM product_variants WHERE is_active = 1").fetchone()["cnt"]
        total_customers = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()["cnt"]
        low_stock_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM product_variants WHERE is_active = 1 AND stock <= 5"
        ).fetchone()["cnt"]

        recent_orders = rows_to_list(
            conn.execute(
                """
                SELECT id, order_number, customer_name, customer_phone, city, total_amount,
                       payment_method, payment_status, order_status, created_at
                FROM orders ORDER BY created_at DESC LIMIT 6
                """
            ).fetchall()
        )
        low_stock_items = rows_to_list(
            conn.execute(
                """
                SELECT v.id, v.sku, v.size, v.color_name, v.color_hex, v.stock,
                       p.name AS product_name, p.image_url
                FROM product_variants v
                JOIN products p ON p.id = v.product_id
                WHERE v.is_active = 1 AND v.stock <= 5
                ORDER BY v.stock ASC, p.name
                LIMIT 8
                """
            ).fetchall()
        )
        sales_by_status = rows_to_list(
            conn.execute(
                "SELECT order_status, COUNT(*) AS count, COALESCE(SUM(total_amount), 0) AS total FROM orders GROUP BY order_status"
            ).fetchall()
        )
        daily_sales = rows_to_list(
            conn.execute(
                """
                SELECT date(created_at) AS day, COUNT(*) AS orders, COALESCE(SUM(total_amount), 0) AS revenue
                FROM orders
                WHERE order_status != 'cancelled' AND created_at >= datetime('now', '-14 days')
                GROUP BY date(created_at)
                ORDER BY day ASC
                """
            ).fetchall()
        )
        top_products = rows_to_list(
            conn.execute(
                """
                SELECT oi.product_name, oi.product_image, SUM(oi.quantity) AS units_sold, SUM(oi.line_total) AS revenue
                FROM order_items oi
                JOIN orders o ON o.id = oi.order_id
                WHERE o.order_status != 'cancelled'
                GROUP BY oi.product_name, oi.product_image
                ORDER BY units_sold DESC
                LIMIT 5
                """
            ).fetchall()
        )

    return 200, {
        "kpis": {
            "total_revenue": round(float(revenue_row["total_revenue"]), 2),
            "total_orders": int(revenue_row["total_orders"]),
            "today_revenue": round(float(today_row["today_revenue"]), 2),
            "today_orders": int(today_row["today_orders"]),
            "pending_orders": int(pending_orders),
            "total_products": int(total_products),
            "total_variants": int(total_variants),
            "total_customers": int(total_customers),
            "low_stock_count": int(low_stock_count),
        },
        "recent_orders": recent_orders,
        "low_stock_items": low_stock_items,
        "sales_by_status": sales_by_status,
        "daily_sales": daily_sales,
        "top_products": top_products,
        "integrations": Settings.integrations_status(),
    }


# -------------------- 2. Categories --------------------

def handle_list_categories() -> tuple[int, dict]:
    with db_session() as conn:
        rows = rows_to_list(
            conn.execute(
                """
                SELECT c.*, COUNT(p.id) AS product_count
                FROM categories c
                LEFT JOIN products p ON p.category_id = c.id
                GROUP BY c.id
                ORDER BY c.sort_order, c.name
                """
            ).fetchall()
        )
    return 200, {"categories": rows}


def handle_create_category(body: dict) -> tuple[int, dict]:
    name = clean_str(body.get("name"), "Category Name", required=True, max_len=100)
    desc = clean_str(body.get("description"), "Description", required=False, max_len=400)
    img = safe_url(body.get("image_url", ""))
    sort_order = clean_int(body.get("sort_order", 0), "Sort order", min_val=0, max_val=999, default=0)
    is_active = clean_bool(body.get("is_active"), default=True)

    with db_session() as conn:
        slug = _unique_slug(conn, "categories", body.get("slug") or name)
        cur = conn.execute(
            """
            INSERT INTO categories (name, slug, description, image_url, sort_order, is_active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, slug, desc, img, sort_order, is_active),
        )
        cat = dict(conn.execute("SELECT * FROM categories WHERE id = ?", (cur.lastrowid,)).fetchone())
    return 201, {"category": cat}


def handle_update_category(cat_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not existing:
            return 404, {"error": "Category not found."}
        name = clean_str(body.get("name", existing["name"]), "Category Name", required=True, max_len=100)
        desc = clean_str(body.get("description", existing["description"]), "Description", required=False, max_len=400)
        img = safe_url(body.get("image_url", existing["image_url"]))
        sort_order = clean_int(body.get("sort_order", existing["sort_order"]), "Sort order", min_val=0, max_val=999, default=0)
        is_active = clean_bool(body.get("is_active", existing["is_active"]))
        slug = _unique_slug(conn, "categories", body.get("slug") or name, exclude_id=cat_id)
        conn.execute(
            """
            UPDATE categories
            SET name = ?, slug = ?, description = ?, image_url = ?, sort_order = ?, is_active = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (name, slug, desc, img, sort_order, is_active, cat_id),
        )
        cat = dict(conn.execute("SELECT * FROM categories WHERE id = ?", (cat_id,)).fetchone())
    return 200, {"category": cat}


def handle_delete_category(cat_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not existing:
            return 404, {"error": "Category not found."}
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    return 200, {"deleted": True}


# -------------------- 3. Products --------------------

def handle_list_products() -> tuple[int, dict]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT p.*, c.name AS category_name, c.slug AS category_slug
            FROM products p
            LEFT JOIN categories c ON c.id = p.category_id
            ORDER BY p.created_at DESC
            """
        ).fetchall()
        products = [_enrich_product(conn, r, include_inactive_variants=True) for r in rows]
    return 200, {"products": products}


def _sync_product_variants(
    conn,
    prod_id: int,
    sku_prefix: str,
    default_image_url: str,
    inline_variants: list,
    replace_missing: bool = False,
) -> None:
    """Create/update/sync product variants preserving colour-specific image URLs."""
    kept_ids: set[int] = set()
    for v in inline_variants:
        if not isinstance(v, dict):
            continue
        size = clean_str(v.get("size", "M"), "Size", required=True, max_len=20).upper()
        color_name = clean_str(v.get("color_name", "Black"), "Color", required=True, max_len=60)
        color_hex = clean_hex(v.get("color_hex", "#151919"))
        stock = clean_int(v.get("stock", 0), "Stock", min_val=0, max_val=99999, default=0)
        p_override = clean_float(v.get("price_override"), "Price override", min_val=1, allow_none=True)
        v_img = safe_url(v.get("image_url", ""), default="") or default_image_url
        is_active = clean_bool(v.get("is_active"), default=True)
        raw_sku = clean_str(v.get("sku", ""), "SKU", max_len=64).upper()
        sku = raw_sku or f"{sku_prefix}-{color_name[:3].upper().replace(' ', '')}-{size}-{secrets.token_hex(2).upper()}"

        raw_id = v.get("id")
        existing = None
        if raw_id not in (None, "") and str(raw_id).isdigit():
            existing = conn.execute(
                "SELECT id FROM product_variants WHERE id = ? AND product_id = ?",
                (int(raw_id), prod_id),
            ).fetchone()
        if not existing:
            existing = conn.execute(
                "SELECT id FROM product_variants WHERE product_id = ? AND UPPER(size) = ? AND LOWER(color_name) = ?",
                (prod_id, size, color_name.lower()),
            ).fetchone()

        if existing:
            vid = int(existing["id"])
            conn.execute(
                """
                UPDATE product_variants
                SET sku = ?, size = ?, color_name = ?, color_hex = ?, price_override = ?,
                    stock = ?, image_url = ?, is_active = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (sku, size, color_name, color_hex, p_override, stock, v_img, is_active, vid),
            )
            kept_ids.add(vid)
        else:
            # Ensure SKU uniqueness if auto-generated or colliding
            sku_check = conn.execute("SELECT id FROM product_variants WHERE sku = ?", (sku,)).fetchone()
            if sku_check:
                sku = f"{sku}-{secrets.token_hex(2).upper()}"
            cur = conn.execute(
                """
                INSERT INTO product_variants (
                    product_id, sku, size, color_name, color_hex, price_override, stock, image_url, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (prod_id, sku, size, color_name, color_hex, p_override, stock, v_img, is_active),
            )
            kept_ids.add(int(cur.lastrowid))

    if replace_missing:
        existing_rows = conn.execute(
            "SELECT id FROM product_variants WHERE product_id = ?", (prod_id,)
        ).fetchall()
        for er in existing_rows:
            if int(er["id"]) not in kept_ids:
                conn.execute("DELETE FROM product_variants WHERE id = ?", (int(er["id"]),))


def _recalc_customer_stats(conn, customer_id: int | None) -> None:
    if not customer_id:
        return
    row = conn.execute(
        """
        SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS spent
        FROM orders
        WHERE customer_id = ? AND order_status != 'cancelled'
        """,
        (customer_id,),
    ).fetchone()
    conn.execute(
        """
        UPDATE customers
        SET total_orders = ?, total_spent = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (int(row["cnt"]), round(float(row["spent"]), 2), customer_id),
    )


def handle_create_product(body: dict) -> tuple[int, dict]:
    name = clean_str(body.get("name"), "Product Name", required=True, max_len=160)
    category_id = body.get("category_id")
    cat_id_val = clean_int(category_id, "Category", min_val=1) if category_id not in (None, "") else None
    sku_prefix = clean_str(body.get("sku_prefix", ""), "SKU Prefix", max_len=40).upper()
    short_desc = clean_str(body.get("short_description", ""), "Short Description", max_len=300)
    description = clean_str(body.get("description", ""), "Description", max_len=3000)
    fabric_care = clean_str(body.get("fabric_care", ""), "Fabric & Care", max_len=500)
    fit_note = clean_str(body.get("fit_note", ""), "Fit Note", max_len=300)
    base_price = clean_float(body.get("base_price"), "Price", min_val=1)
    mrp = clean_float(body.get("mrp", base_price), "MRP", min_val=base_price)
    image_url = safe_url(body.get("image_url", "/assets/images/prod_oversized_tee.jpg"))
    tags = body.get("tags") if isinstance(body.get("tags"), list) else [
        t.strip() for t in str(body.get("tags", "")).split(",") if t.strip()
    ]
    gallery = body.get("gallery") if isinstance(body.get("gallery"), list) else [image_url]
    gallery = [safe_url(u) for u in gallery if u]
    is_featured = clean_bool(body.get("is_featured"), default=False)
    is_new = clean_bool(body.get("is_new_arrival"), default=True)
    is_active = clean_bool(body.get("is_active"), default=True)

    with db_session() as conn:
        slug = _unique_slug(conn, "products", body.get("slug") or name)
        if not sku_prefix:
            sku_prefix = f"FZ-{slug[:6].upper().replace('-', '')}"
        cur = conn.execute(
            """
            INSERT INTO products (
                category_id, name, slug, sku_prefix, short_description, description,
                fabric_care, fit_note, base_price, mrp, image_url, gallery_json,
                tags_json, is_featured, is_new_arrival, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cat_id_val, name, slug, sku_prefix, short_desc, description,
                fabric_care, fit_note, base_price, mrp, image_url,
                json.dumps(gallery), json.dumps(tags), is_featured, is_new, is_active,
            ),
        )
        prod_id = int(cur.lastrowid)

        # Create initial variants supplied inline (preserving colour-specific images)
        inline_variants = body.get("variants")
        if isinstance(inline_variants, list) and inline_variants:
            _sync_product_variants(conn, prod_id, sku_prefix, image_url, inline_variants, replace_missing=False)

        row = conn.execute(
            """
            SELECT p.*, c.name AS category_name, c.slug AS category_slug
            FROM products p LEFT JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (prod_id,),
        ).fetchone()
        product = _enrich_product(conn, row, include_inactive_variants=True)
    return 201, {"product": product}


def handle_update_product(prod_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM products WHERE id = ?", (prod_id,)).fetchone()
        if not existing:
            return 404, {"error": "Product not found."}
        name = clean_str(body.get("name", existing["name"]), "Product Name", required=True, max_len=160)
        cat_raw = body.get("category_id", existing["category_id"])
        cat_id_val = clean_int(cat_raw, "Category", min_val=1) if cat_raw not in (None, "") else None
        sku_prefix = clean_str(body.get("sku_prefix", existing["sku_prefix"]), "SKU Prefix", max_len=40).upper()
        short_desc = clean_str(body.get("short_description", existing["short_description"]), "Short Description", max_len=300)
        description = clean_str(body.get("description", existing["description"]), "Description", max_len=3000)
        fabric_care = clean_str(body.get("fabric_care", existing["fabric_care"]), "Fabric & Care", max_len=500)
        fit_note = clean_str(body.get("fit_note", existing["fit_note"]), "Fit Note", max_len=300)
        base_price = clean_float(body.get("base_price", existing["base_price"]), "Price", min_val=1)
        mrp = clean_float(body.get("mrp", existing["mrp"]), "MRP", min_val=base_price)
        image_url = safe_url(body.get("image_url", existing["image_url"]))

        if "tags" in body:
            tags = body["tags"] if isinstance(body["tags"], list) else [
                t.strip() for t in str(body["tags"]).split(",") if t.strip()
            ]
            tags_json = json.dumps(tags)
        else:
            tags_json = existing["tags_json"]

        if "gallery" in body and isinstance(body["gallery"], list):
            gallery_json = json.dumps([safe_url(u) for u in body["gallery"] if u])
        else:
            gallery_json = existing["gallery_json"]

        is_featured = clean_bool(body.get("is_featured", existing["is_featured"]))
        is_new = clean_bool(body.get("is_new_arrival", existing["is_new_arrival"]))
        is_active = clean_bool(body.get("is_active", existing["is_active"]))
        slug = _unique_slug(conn, "products", body.get("slug") or name, exclude_id=prod_id)

        conn.execute(
            """
            UPDATE products
            SET category_id = ?, name = ?, slug = ?, sku_prefix = ?, short_description = ?,
                description = ?, fabric_care = ?, fit_note = ?, base_price = ?, mrp = ?,
                image_url = ?, gallery_json = ?, tags_json = ?, is_featured = ?,
                is_new_arrival = ?, is_active = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                cat_id_val, name, slug, sku_prefix, short_desc, description, fabric_care,
                fit_note, base_price, mrp, image_url, gallery_json, tags_json,
                is_featured, is_new, is_active, prod_id,
            ),
        )
        if "variants" in body and isinstance(body.get("variants"), list):
            replace_missing = bool(body.get("sync_variants", True))
            _sync_product_variants(
                conn,
                prod_id,
                sku_prefix or f"FZ-{slug[:6].upper().replace('-', '')}",
                image_url,
                body["variants"],
                replace_missing=replace_missing,
            )
        row = conn.execute(
            """
            SELECT p.*, c.name AS category_name, c.slug AS category_slug
            FROM products p LEFT JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (prod_id,),
        ).fetchone()
        product = _enrich_product(conn, row, include_inactive_variants=True)
    return 200, {"product": product}


def handle_delete_product(prod_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM products WHERE id = ?", (prod_id,)).fetchone()
        if not existing:
            return 404, {"error": "Product not found."}
        conn.execute("DELETE FROM products WHERE id = ?", (prod_id,))
    return 200, {"deleted": True}


# -------------------- 4. Variants & 5. Inventory --------------------

def handle_list_variants(params: dict[str, list[str]]) -> tuple[int, dict]:
    low_stock = (params.get("low_stock", [""])[0] or "").lower() in ("1", "true")
    prod_id = params.get("product_id", [""])[0]
    sql = """
        SELECT v.*, p.name AS product_name, p.base_price, p.image_url AS product_image, p.slug AS product_slug
        FROM product_variants v
        JOIN products p ON p.id = v.product_id
        WHERE 1=1
    """
    args: list = []
    if low_stock:
        sql += " AND v.stock <= 5"
    if prod_id and prod_id.isdigit():
        sql += " AND v.product_id = ?"
        args.append(int(prod_id))
    sql += " ORDER BY v.stock ASC, p.name, v.color_name, v.size"
    with db_session() as conn:
        rows = rows_to_list(conn.execute(sql, args).fetchall())
    return 200, {"variants": rows}


def handle_create_variant(body: dict) -> tuple[int, dict]:
    product_id = clean_int(body.get("product_id"), "Product", min_val=1)
    size = clean_str(body.get("size"), "Size", required=True, max_len=20).upper()
    color_name = clean_str(body.get("color_name"), "Color Name", required=True, max_len=60)
    color_hex = clean_hex(body.get("color_hex", "#151919"))
    price_override = clean_float(body.get("price_override"), "Price Override", min_val=1, allow_none=True)
    stock = clean_int(body.get("stock", 0), "Stock", min_val=0, max_val=99999, default=0)
    is_active = clean_bool(body.get("is_active"), default=True)
    image_url = safe_url(body.get("image_url", ""))

    with db_session() as conn:
        prod = conn.execute("SELECT id, sku_prefix, image_url FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            return 404, {"error": "Product not found."}
        sku = clean_str(
            body.get("sku") or f"{prod['sku_prefix'] or 'FZ'}-{color_name[:3].upper()}-{size}-{secrets.token_hex(1).upper()}",
            "SKU",
            max_len=64,
        ).upper()
        cur = conn.execute(
            """
            INSERT INTO product_variants (product_id, sku, size, color_name, color_hex, price_override, stock, image_url, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (product_id, sku, size, color_name, color_hex, price_override, stock, image_url or prod["image_url"], is_active),
        )
        variant = dict(conn.execute("SELECT * FROM product_variants WHERE id = ?", (cur.lastrowid,)).fetchone())
    return 201, {"variant": variant}


def handle_update_variant(variant_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM product_variants WHERE id = ?", (variant_id,)).fetchone()
        if not existing:
            return 404, {"error": "Variant not found."}
        size = clean_str(body.get("size", existing["size"]), "Size", required=True, max_len=20).upper()
        color_name = clean_str(body.get("color_name", existing["color_name"]), "Color Name", required=True, max_len=60)
        color_hex = clean_hex(body.get("color_hex", existing["color_hex"]))
        sku = clean_str(body.get("sku", existing["sku"]), "SKU", required=True, max_len=64).upper()
        price_override = (
            clean_float(body.get("price_override"), "Price Override", min_val=1, allow_none=True)
            if "price_override" in body
            else existing["price_override"]
        )
        if "stock_delta" in body and body["stock_delta"] not in (None, ""):
            delta = clean_int(body["stock_delta"], "Stock delta", min_val=-9999, max_val=9999)
            stock = max(0, int(existing["stock"]) + delta)
        else:
            stock = clean_int(body.get("stock", existing["stock"]), "Stock", min_val=0, max_val=99999)
        is_active = clean_bool(body.get("is_active", existing["is_active"]))
        image_url = safe_url(body.get("image_url", existing["image_url"]))

        conn.execute(
            """
            UPDATE product_variants
            SET sku = ?, size = ?, color_name = ?, color_hex = ?, price_override = ?,
                stock = ?, image_url = ?, is_active = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (sku, size, color_name, color_hex, price_override, stock, image_url, is_active, variant_id),
        )
        variant = dict(conn.execute("SELECT * FROM product_variants WHERE id = ?", (variant_id,)).fetchone())
    return 200, {"variant": variant}


def handle_delete_variant(variant_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM product_variants WHERE id = ?", (variant_id,)).fetchone()
        if not existing:
            return 404, {"error": "Variant not found."}
        conn.execute("DELETE FROM product_variants WHERE id = ?", (variant_id,))
    return 200, {"deleted": True}


# -------------------- 6. Orders --------------------

def handle_list_orders(params: dict[str, list[str]]) -> tuple[int, dict]:
    status = (params.get("status", [""])[0] or "").strip().lower()
    search = (params.get("q", [""])[0] or "").strip()
    sql = "SELECT * FROM orders WHERE 1=1"
    args: list = []
    if status and status != "all":
        sql += " AND order_status = ?"
        args.append(status)
    if search:
        like = f"%{search}%"
        sql += " AND (order_number LIKE ? OR customer_name LIKE ? OR customer_phone LIKE ? OR awb_code LIKE ?)"
        args.extend([like, like, like, like])
    sql += " ORDER BY created_at DESC LIMIT 200"

    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
        orders = [_serialize_order(conn, r) for r in rows]
    return 200, {"orders": orders}


def handle_get_order(order_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return 404, {"error": "Order not found."}
        return 200, {"order": _serialize_order(conn, row)}


def handle_update_order(order_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not existing:
            return 404, {"error": "Order not found."}

        new_status = clean_str(body.get("order_status", existing["order_status"]), "Order status").lower()
        new_pay_status = clean_str(body.get("payment_status", existing["payment_status"]), "Payment status").lower()
        if new_status not in ALLOWED_ORDER_STATUSES:
            return 400, {"error": f"Invalid order status. Allowed: {', '.join(ALLOWED_ORDER_STATUSES)}"}
        if new_pay_status not in ALLOWED_PAYMENT_STATUSES:
            return 400, {"error": f"Invalid payment status. Allowed: {', '.join(ALLOWED_PAYMENT_STATUSES)}"}

        courier_name = clean_str(body.get("courier_name", existing["courier_name"]), "Courier", max_len=100)
        awb_code = clean_str(body.get("awb_code", existing["awb_code"]), "AWB", max_len=100)
        tracking_url = safe_url(body.get("tracking_url", existing["tracking_url"]))
        note = clean_str(body.get("note", ""), "Note", max_len=300)

        # Auto-restore inventory when order is cancelled for the first time
        stock_restored = int(existing["stock_restored"] or 0)
        if new_status == "cancelled" and existing["order_status"] != "cancelled" and not stock_restored:
            items = conn.execute("SELECT variant_id, quantity FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
            for it in items:
                if it["variant_id"] is not None:
                    conn.execute(
                        "UPDATE product_variants SET stock = stock + ?, updated_at = datetime('now') WHERE id = ?",
                        (it["quantity"], it["variant_id"]),
                    )
            stock_restored = 1

        conn.execute(
            """
            UPDATE orders
            SET order_status = ?, payment_status = ?, courier_name = ?, awb_code = ?,
                tracking_url = ?, stock_restored = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (new_status, new_pay_status, courier_name, awb_code, tracking_url, stock_restored, order_id),
        )
        if new_status != existing["order_status"] or note:
            conn.execute(
                "INSERT INTO order_status_history (order_id, status, note) VALUES (?, ?, ?)",
                (order_id, new_status, note or f"Status updated to {new_status} by Admin."),
            )

        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        _recalc_customer_stats(conn, updated["customer_id"])
        serialized = _serialize_order(conn, updated)
        settings_rows = conn.execute("SELECT key, value FROM store_settings").fetchall()
        settings_map = {r["key"]: r["value"] for r in settings_rows}

    email_result = None
    want_email = bool(body.get("send_tracking_email"))
    status_became_shipped = new_status == "shipped" and existing["order_status"] != "shipped"
    smtp_cfg = email_service.resolve_smtp_config(settings_map)
    if (status_became_shipped and smtp_cfg["auto_enabled"]) or (new_status == "shipped" and want_email):
        email_result = email_service.send_shipping_email(serialized, settings_map)
        note_text = (
            f"Tracking email sent to {email_result.get('to')} from {email_result.get('from')}."
            if email_result.get("sent")
            else f"Tracking email not sent: {email_result.get('message')}"
        )
        with db_session() as conn:
            conn.execute(
                "INSERT INTO order_status_history (order_id, status, note) VALUES (?, ?, ?)",
                (order_id, new_status, note_text),
            )
            refreshed = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            serialized = _serialize_order(conn, refreshed)

    return 200, {"order": serialized, "email_notification": email_result}


def handle_delete_order(order_id: int, params: dict[str, list[str]] | None = None) -> tuple[int, dict]:
    params = params or {}
    restore_param = (params.get("restore_stock", [""])[0] or "").strip().lower()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not existing:
            return 404, {"error": "Order not found."}

        customer_id = existing["customer_id"]
        should_restore = False
        if restore_param in ("1", "true", "yes"):
            should_restore = not int(existing["stock_restored"] or 0)
        elif restore_param in ("0", "false", "no"):
            should_restore = False
        else:
            # Default: restore stock only for active/unfulfilled orders (never re-add delivered/cancelled orders)
            should_restore = (
                existing["order_status"] not in ("cancelled", "delivered")
                and not int(existing["stock_restored"] or 0)
            )

        if should_restore:
            items = conn.execute(
                "SELECT variant_id, quantity FROM order_items WHERE order_id = ?", (order_id,)
            ).fetchall()
            for it in items:
                if it["variant_id"] is not None:
                    conn.execute(
                        "UPDATE product_variants SET stock = stock + ?, updated_at = datetime('now') WHERE id = ?",
                        (it["quantity"], it["variant_id"]),
                    )

        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        _recalc_customer_stats(conn, customer_id)
    return 200, {"deleted": True, "stock_restored": should_restore}


def handle_push_shiprocket(order_id: int) -> tuple[int, dict]:
    if not Settings.shiprocket_configured():
        return 503, {
            "error": (
                "Shiprocket API credentials (SHIPROCKET_EMAIL, SHIPROCKET_PASSWORD) are not configured in .env. "
                "Enter courier name and AWB manually until live Shiprocket credentials are added."
            ),
            "code": "SHIPROCKET_NOT_CONFIGURED",
            "configured": False,
        }
    with db_session() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return 404, {"error": "Order not found."}
        items = rows_to_list(conn.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall())
        result = shiprocket_service.create_shipment_order(dict(row), items)
        sr_order_id = str(result.get("order_id", ""))
        sr_shipment_id = str(result.get("shipment_id", ""))
        awb = str(result.get("awb_code", ""))
        conn.execute(
            """
            UPDATE orders
            SET shiprocket_order_id = ?, shiprocket_shipment_id = ?,
                awb_code = CASE WHEN ? != '' THEN ? ELSE awb_code END,
                courier_name = CASE WHEN courier_name = '' THEN 'Shiprocket' ELSE courier_name END,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (sr_order_id, sr_shipment_id, awb, awb, order_id),
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, status, note) VALUES (?, ?, ?)",
            (order_id, row["order_status"], f"Shipment pushed to Shiprocket (ID: {sr_shipment_id})."),
        )
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return 200, {"shiprocket": result, "order": _serialize_order(conn, updated)}


# -------------------- 7. Customers --------------------

def handle_list_customers(params: dict[str, list[str]]) -> tuple[int, dict]:
    search = (params.get("q", [""])[0] or "").strip()
    sql = "SELECT * FROM customers WHERE 1=1"
    args: list = []
    if search:
        like = f"%{search}%"
        sql += " AND (name LIKE ? OR phone LIKE ? OR email LIKE ? OR city LIKE ?)"
        args.extend([like, like, like, like])
    sql += " ORDER BY total_spent DESC, created_at DESC LIMIT 200"
    with db_session() as conn:
        customers = rows_to_list(conn.execute(sql, args).fetchall())
        for c in customers:
            c["orders"] = rows_to_list(
                conn.execute(
                    """
                    SELECT id, order_number, total_amount, payment_method, payment_status, order_status, created_at
                    FROM orders WHERE customer_id = ? ORDER BY created_at DESC LIMIT 20
                    """,
                    (c["id"],),
                ).fetchall()
            )
    return 200, {"customers": customers}


def handle_delete_customer(customer_id: int, params: dict[str, list[str]] | None = None) -> tuple[int, dict]:
    params = params or {}
    delete_orders = (params.get("delete_orders", ["0"])[0] or "").strip().lower() in ("1", "true", "yes")
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT id, name FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not existing:
            return 404, {"error": "Customer not found."}

        deleted_orders_count = 0
        if delete_orders:
            cur = conn.execute("DELETE FROM orders WHERE customer_id = ?", (customer_id,))
            deleted_orders_count = int(cur.rowcount or 0)

        conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
    return 200, {"deleted": True, "deleted_orders": deleted_orders_count}


# -------------------- 8. Coupons --------------------

def handle_list_coupons() -> tuple[int, dict]:
    with db_session() as conn:
        coupons = rows_to_list(conn.execute("SELECT * FROM coupons ORDER BY created_at DESC").fetchall())
    return 200, {"coupons": coupons}


def handle_create_coupon(body: dict) -> tuple[int, dict]:
    code = clean_str(body.get("code"), "Coupon Code", required=True, max_len=32).upper().replace(" ", "")
    desc = clean_str(body.get("description", ""), "Description", max_len=240)
    d_type = clean_str(body.get("discount_type", "percent"), "Discount type").lower()
    if d_type not in ("percent", "flat"):
        return 400, {"error": "discount_type must be 'percent' or 'flat'."}
    d_val = clean_float(body.get("discount_value"), "Discount value", min_val=1, max_val=90 if d_type == "percent" else 50000)
    min_order = clean_float(body.get("min_order_amount", 0), "Min order", min_val=0)
    max_disc = clean_float(body.get("max_discount_amount"), "Max discount", min_val=0, allow_none=True)
    usage_limit = clean_int(body.get("usage_limit"), "Usage limit", min_val=1, max_val=1000000) if body.get("usage_limit") not in (None, "") else None
    expires_at = clean_str(body.get("expires_at", ""), "Expiry date", max_len=40) or None
    is_active = clean_bool(body.get("is_active"), default=True)

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO coupons (code, description, discount_type, discount_value, min_order_amount, max_discount_amount, usage_limit, expires_at, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (code, desc, d_type, d_val, min_order, max_disc, usage_limit, expires_at, is_active),
        )
        coupon = dict(conn.execute("SELECT * FROM coupons WHERE id = ?", (cur.lastrowid,)).fetchone())
    return 201, {"coupon": coupon}


def handle_update_coupon(coupon_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM coupons WHERE id = ?", (coupon_id,)).fetchone()
        if not existing:
            return 404, {"error": "Coupon not found."}
        code = clean_str(body.get("code", existing["code"]), "Coupon Code", required=True, max_len=32).upper().replace(" ", "")
        desc = clean_str(body.get("description", existing["description"]), "Description", max_len=240)
        d_type = clean_str(body.get("discount_type", existing["discount_type"]), "Discount type").lower()
        d_val = clean_float(body.get("discount_value", existing["discount_value"]), "Discount value", min_val=1, max_val=90 if d_type == "percent" else 50000)
        min_order = clean_float(body.get("min_order_amount", existing["min_order_amount"]), "Min order", min_val=0)
        max_disc = clean_float(body.get("max_discount_amount"), "Max discount", min_val=0, allow_none=True) if "max_discount_amount" in body else existing["max_discount_amount"]
        usage_limit = (
            (clean_int(body["usage_limit"], "Usage limit", min_val=1) if body["usage_limit"] not in (None, "") else None)
            if "usage_limit" in body
            else existing["usage_limit"]
        )
        expires_at = clean_str(body.get("expires_at", existing["expires_at"] or ""), "Expiry", max_len=40) or None
        is_active = clean_bool(body.get("is_active", existing["is_active"]))
        conn.execute(
            """
            UPDATE coupons
            SET code = ?, description = ?, discount_type = ?, discount_value = ?, min_order_amount = ?,
                max_discount_amount = ?, usage_limit = ?, expires_at = ?, is_active = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (code, desc, d_type, d_val, min_order, max_disc, usage_limit, expires_at, is_active, coupon_id),
        )
        coupon = dict(conn.execute("SELECT * FROM coupons WHERE id = ?", (coupon_id,)).fetchone())
    return 200, {"coupon": coupon}


def handle_delete_coupon(coupon_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM coupons WHERE id = ?", (coupon_id,)).fetchone()
        if not existing:
            return 404, {"error": "Coupon not found."}
        conn.execute("DELETE FROM coupons WHERE id = ?", (coupon_id,))
    return 200, {"deleted": True}


# -------------------- 9. Banners --------------------

def handle_list_banners() -> tuple[int, dict]:
    with db_session() as conn:
        banners = rows_to_list(conn.execute("SELECT * FROM banners ORDER BY sort_order, id").fetchall())
    return 200, {"banners": banners}


def handle_create_banner(body: dict) -> tuple[int, dict]:
    title = clean_str(body.get("title"), "Banner Title", required=True, max_len=140)
    eyebrow = clean_str(body.get("eyebrow", ""), "Eyebrow", max_len=80)
    subtitle = clean_str(body.get("subtitle", ""), "Subtitle", max_len=260)
    image_url = safe_url(body.get("image_url", "/assets/images/hero_main.jpg"))
    cta_label = clean_str(body.get("cta_label", "Shop Now"), "CTA Label", max_len=60)
    cta_link = safe_url(body.get("cta_link", "#shop"), default="#shop")
    placement = clean_str(body.get("placement", "hero"), "Placement").lower()
    if placement not in ("hero", "campaign", "promo_strip"):
        return 400, {"error": "placement must be hero, campaign, or promo_strip."}
    sort_order = clean_int(body.get("sort_order", 0), "Sort order", min_val=0, max_val=999, default=0)
    is_active = clean_bool(body.get("is_active"), default=True)

    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO banners (eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order, is_active),
        )
        banner = dict(conn.execute("SELECT * FROM banners WHERE id = ?", (cur.lastrowid,)).fetchone())
    return 201, {"banner": banner}


def handle_update_banner(banner_id: int, body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM banners WHERE id = ?", (banner_id,)).fetchone()
        if not existing:
            return 404, {"error": "Banner not found."}
        title = clean_str(body.get("title", existing["title"]), "Banner Title", required=True, max_len=140)
        eyebrow = clean_str(body.get("eyebrow", existing["eyebrow"]), "Eyebrow", max_len=80)
        subtitle = clean_str(body.get("subtitle", existing["subtitle"]), "Subtitle", max_len=260)
        image_url = safe_url(body.get("image_url", existing["image_url"]))
        cta_label = clean_str(body.get("cta_label", existing["cta_label"]), "CTA Label", max_len=60)
        cta_link = safe_url(body.get("cta_link", existing["cta_link"]), default="#shop")
        placement = clean_str(body.get("placement", existing["placement"]), "Placement").lower()
        sort_order = clean_int(body.get("sort_order", existing["sort_order"]), "Sort order", min_val=0, max_val=999, default=0)
        is_active = clean_bool(body.get("is_active", existing["is_active"]))
        conn.execute(
            """
            UPDATE banners
            SET eyebrow = ?, title = ?, subtitle = ?, image_url = ?, cta_label = ?, cta_link = ?,
                placement = ?, sort_order = ?, is_active = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order, is_active, banner_id),
        )
        banner = dict(conn.execute("SELECT * FROM banners WHERE id = ?", (banner_id,)).fetchone())
    return 200, {"banner": banner}


def handle_delete_banner(banner_id: int) -> tuple[int, dict]:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM banners WHERE id = ?", (banner_id,)).fetchone()
        if not existing:
            return 404, {"error": "Banner not found."}
        conn.execute("DELETE FROM banners WHERE id = ?", (banner_id,))
    return 200, {"deleted": True}


# -------------------- 10. Reports --------------------

def handle_reports(params: dict[str, list[str]]) -> tuple[int, dict]:
    days = clean_int(params.get("days", ["30"])[0], "days", min_val=1, max_val=365, default=30)
    with db_session() as conn:
        summary = dict(
            conn.execute(
                """
                SELECT COUNT(*) AS order_count,
                       COALESCE(SUM(CASE WHEN order_status != 'cancelled' THEN total_amount ELSE 0 END), 0) AS gross_revenue,
                       COALESCE(SUM(CASE WHEN order_status != 'cancelled' THEN discount_amount ELSE 0 END), 0) AS total_discounts,
                       COALESCE(SUM(CASE WHEN order_status = 'cancelled' THEN 1 ELSE 0 END), 0) AS cancelled_count,
                       COALESCE(AVG(CASE WHEN order_status != 'cancelled' THEN total_amount END), 0) AS avg_order_value
                FROM orders
                WHERE created_at >= datetime('now', ?)
                """,
                (f"-{days} days",),
            ).fetchone()
        )
        by_payment = rows_to_list(
            conn.execute(
                """
                SELECT payment_method, COUNT(*) AS orders, COALESCE(SUM(total_amount), 0) AS revenue
                FROM orders
                WHERE order_status != 'cancelled' AND created_at >= datetime('now', ?)
                GROUP BY payment_method
                """,
                (f"-{days} days",),
            ).fetchall()
        )
        by_city = rows_to_list(
            conn.execute(
                """
                SELECT city, state, COUNT(*) AS orders, COALESCE(SUM(total_amount), 0) AS revenue
                FROM orders
                WHERE order_status != 'cancelled' AND created_at >= datetime('now', ?)
                GROUP BY city, state
                ORDER BY revenue DESC LIMIT 10
                """,
                (f"-{days} days",),
            ).fetchall()
        )
        by_category = rows_to_list(
            conn.execute(
                """
                SELECT COALESCE(c.name, 'Uncategorized') AS category,
                       SUM(oi.quantity) AS units,
                       SUM(oi.line_total) AS revenue
                FROM order_items oi
                JOIN orders o ON o.id = oi.order_id
                LEFT JOIN products p ON p.id = oi.product_id
                LEFT JOIN categories c ON c.id = p.category_id
                WHERE o.order_status != 'cancelled' AND o.created_at >= datetime('now', ?)
                GROUP BY c.name
                ORDER BY revenue DESC
                """,
                (f"-{days} days",),
            ).fetchall()
        )
        daily = rows_to_list(
            conn.execute(
                """
                SELECT date(created_at) AS day,
                       COUNT(*) AS orders,
                       COALESCE(SUM(CASE WHEN order_status != 'cancelled' THEN total_amount ELSE 0 END), 0) AS revenue
                FROM orders
                WHERE created_at >= datetime('now', ?)
                GROUP BY date(created_at)
                ORDER BY day ASC
                """,
                (f"-{days} days",),
            ).fetchall()
        )
    return 200, {
        "days": days,
        "summary": {k: round(float(v), 2) if isinstance(v, float) else v for k, v in summary.items()},
        "by_payment": by_payment,
        "by_city": by_city,
        "by_category": by_category,
        "daily": daily,
    }


def handle_export_orders_csv() -> tuple[int, str]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT order_number, created_at, customer_name, customer_phone, customer_email,
                   city, state, pincode, subtotal, discount_amount, coupon_code, shipping_fee,
                   total_amount, payment_method, payment_status, order_status, courier_name, awb_code
            FROM orders ORDER BY created_at DESC
            """
        ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Order Number", "Date", "Customer Name", "Phone", "Email",
        "City", "State", "Pincode", "Subtotal", "Discount", "Coupon",
        "Shipping Fee", "Total", "Payment Method", "Payment Status",
        "Order Status", "Courier", "AWB",
    ])
    for r in rows:
        writer.writerow(list(r))
    return 200, buf.getvalue()


# -------------------- 11. Settings & Uploads & Backup --------------------

ALLOWED_SETTING_KEYS = {
    "store_name", "store_tagline", "phone", "whatsapp", "instagram", "email",
    "address", "city", "state", "pincode", "delivery_coverage",
    "shipping_fee", "free_shipping_threshold", "cod_enabled", "cod_fee", "announcement_text",
    "smtp_host", "smtp_port", "smtp_user", "smtp_password", "smtp_from_name", "smtp_from_email", "smtp_auto_email",
}


def _safe_settings_response(settings: dict[str, str]) -> dict[str, str]:
    safe = dict(settings)
    pw_set = bool(safe.get("smtp_password"))
    if "smtp_password" in safe:
        safe["smtp_password"] = ""
    safe["smtp_password_set"] = "true" if pw_set else "false"
    return safe


def handle_get_settings() -> tuple[int, dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT key, value FROM store_settings").fetchall()
        settings = {r["key"]: r["value"] for r in rows}
    smtp_cfg = email_service.resolve_smtp_config(settings)
    integrations = Settings.integrations_status()
    integrations["smtp"] = {"configured": smtp_cfg["configured"], "from_email": smtp_cfg["from_email"]}
    return 200, {"settings": _safe_settings_response(settings), "integrations": integrations}


def handle_update_settings(body: dict) -> tuple[int, dict]:
    with db_session() as conn:
        for key, value in body.items():
            if key not in ALLOWED_SETTING_KEYS:
                continue
            cleaned = clean_str(value, key, max_len=400)
            # Keep existing SMTP password if the admin left the password box blank when saving other settings
            if key == "smtp_password" and cleaned == "":
                continue
            conn.execute(
                """
                INSERT INTO store_settings (key, value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')
                """,
                (key, cleaned),
            )
        rows = conn.execute("SELECT key, value FROM store_settings").fetchall()
        settings = {r["key"]: r["value"] for r in rows}
    smtp_cfg = email_service.resolve_smtp_config(settings)
    return 200, {
        "settings": _safe_settings_response(settings),
        "smtp_configured": smtp_cfg["configured"],
        "message": "Store settings updated successfully.",
    }


def handle_send_test_email(body: dict) -> tuple[int, dict]:
    to_email = clean_email(body.get("to_email"), required=True, field="Test Recipient Email")
    with db_session() as conn:
        rows = conn.execute("SELECT key, value FROM store_settings").fetchall()
        settings = {r["key"]: r["value"] for r in rows}
    result = email_service.send_test_email(to_email, settings)
    status = 200 if result.get("sent") else (503 if not result.get("configured") else 500)
    return status, result


def handle_upload_image(body: dict) -> tuple[int, dict]:
    """Safe base64 image upload endpoint supporting PNG/JPEG/WEBP up to 4 MB."""
    filename = clean_str(body.get("filename", "upload.png"), "Filename", max_len=120)
    data_url = clean_str(body.get("data_url", ""), "Image data", required=True, max_len=6_500_000)

    ext_map = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/webp": ".webp",
    }
    if "," not in data_url or not data_url.startswith("data:image/"):
        return 400, {"error": "Invalid image data URL."}
    header, b64_part = data_url.split(",", 1)
    mime = header.split(";")[0].replace("data:", "").strip().lower()
    if mime not in ext_map:
        return 400, {"error": "Only PNG, JPG, and WEBP images are allowed."}
    try:
        raw = base64.b64decode(b64_part, validate=True)
    except Exception:
        return 400, {"error": "Corrupted base64 image payload."}
    if len(raw) > 4 * 1024 * 1024:
        return 400, {"error": "Image size must be under 4 MB."}

    safe_stem = slugify(Path(filename).stem)[:32]
    out_name = f"{safe_stem}-{secrets.token_hex(4)}{ext_map[mime]}"
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOADS_DIR / out_name).write_bytes(raw)
    return 201, {"url": f"/assets/uploads/{out_name}", "filename": out_name}


def handle_create_backup() -> tuple[int, dict]:
    path = create_backup()
    return 200, {"message": "Database backup created.", "file": path.name, "size_bytes": path.stat().st_size}
