"""Public storefront REST API handlers for FashionZone 04."""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from API.validation import (
    ValidationError,
    clean_email,
    clean_indian_phone,
    clean_int,
    clean_pincode,
    clean_str,
)
from Backend.config import Settings
from Database.db import db_session, row_to_dict, rows_to_list
from Payment import razorpay_service
from Shipping import shiprocket_service


def _parse_json_field(value, fallback):
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
        return parsed if isinstance(parsed, type(fallback)) else fallback
    except Exception:
        return fallback


def _get_settings_map(conn) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM store_settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def _enrich_product(conn, row, include_inactive_variants: bool = False) -> dict:
    prod = dict(row)
    prod["gallery"] = _parse_json_field(prod.pop("gallery_json", "[]"), [])
    prod["tags"] = _parse_json_field(prod.pop("tags_json", "[]"), [])
    if prod["image_url"] and prod["image_url"] not in prod["gallery"]:
        prod["gallery"].insert(0, prod["image_url"])

    if include_inactive_variants:
        v_rows = conn.execute(
            "SELECT * FROM product_variants WHERE product_id = ? ORDER BY color_name, id",
            (prod["id"],),
        ).fetchall()
    else:
        v_rows = conn.execute(
            "SELECT * FROM product_variants WHERE product_id = ? AND is_active = 1 ORDER BY color_name, id",
            (prod["id"],),
        ).fetchall()

    variants = []
    total_stock = 0
    colors_seen: dict[str, dict] = {}
    sizes_seen: list[str] = []
    for vr in v_rows:
        vd = dict(vr)
        eff_price = float(vd["price_override"]) if vd["price_override"] is not None else float(prod["base_price"])
        vd["effective_price"] = eff_price
        variants.append(vd)
        if vd["is_active"]:
            total_stock += int(vd["stock"])
            v_img = (vd.get("image_url") or "").strip()
            c_entry = colors_seen.get(vd["color_name"])
            if not c_entry:
                colors_seen[vd["color_name"]] = {
                    "name": vd["color_name"],
                    "hex": vd["color_hex"],
                    "image_url": v_img,
                }
            elif not c_entry.get("image_url") and v_img:
                c_entry["image_url"] = v_img
            if v_img and v_img not in prod["gallery"]:
                prod["gallery"].append(v_img)
            if vd["size"] not in sizes_seen:
                sizes_seen.append(vd["size"])

    size_rank = {"XS": 1, "S": 2, "M": 3, "L": 4, "XL": 5, "XXL": 6, "XXXL": 7}
    sizes_seen.sort(key=lambda s: size_rank.get(s.upper(), 99))

    prod["variants"] = variants
    prod["total_stock"] = total_stock
    prod["in_stock"] = total_stock > 0
    prod["colors"] = list(colors_seen.values())
    prod["sizes"] = sizes_seen
    mrp = float(prod["mrp"] or 0)
    bp = float(prod["base_price"] or 0)
    prod["discount_percent"] = round(((mrp - bp) / mrp) * 100) if mrp > bp and mrp > 0 else 0
    return prod


def _compute_coupon_discount(conn, code: str, subtotal: float) -> tuple[dict | None, float, str | None]:
    clean_code = (code or "").strip().upper()
    if not clean_code:
        return None, 0.0, None
    row = conn.execute(
        "SELECT * FROM coupons WHERE UPPER(code) = ? AND is_active = 1",
        (clean_code,),
    ).fetchone()
    if not row:
        return None, 0.0, f"Coupon code '{clean_code}' is invalid or inactive."
    coupon = dict(row)
    if coupon.get("expires_at"):
        try:
            exp = datetime.strptime(coupon["expires_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > exp:
                return None, 0.0, f"Coupon '{clean_code}' has expired."
        except ValueError:
            pass
    if coupon.get("usage_limit") is not None and int(coupon["used_count"]) >= int(coupon["usage_limit"]):
        return None, 0.0, f"Coupon '{clean_code}' usage limit has been reached."
    min_amt = float(coupon.get("min_order_amount") or 0)
    if subtotal < min_amt:
        return None, 0.0, f"Minimum order value of ₹{int(min_amt)} required for '{clean_code}'."

    if coupon["discount_type"] == "percent":
        discount = subtotal * (float(coupon["discount_value"]) / 100.0)
        if coupon.get("max_discount_amount") is not None:
            discount = min(discount, float(coupon["max_discount_amount"]))
    else:
        discount = float(coupon["discount_value"])

    discount = round(min(discount, subtotal), 2)
    return coupon, discount, None


def _get_or_create_cart(conn, cart_token: str) -> tuple[int, str]:
    token = (cart_token or "").strip()
    if token:
        row = conn.execute("SELECT id, cart_token FROM carts WHERE cart_token = ?", (token,)).fetchone()
        if row:
            return int(row["id"]), row["cart_token"]
    token = secrets.token_urlsafe(24)
    cur = conn.execute("INSERT INTO carts (cart_token) VALUES (?)", (token,))
    return int(cur.lastrowid), token


def _serialize_cart(conn, cart_id: int, cart_token: str) -> dict:
    settings = _get_settings_map(conn)
    free_threshold = float(settings.get("free_shipping_threshold", "1499"))
    shipping_base = float(settings.get("shipping_fee", "99"))

    rows = conn.execute(
        """
        SELECT ci.id AS item_id, ci.quantity, ci.variant_id, ci.product_id,
               p.name AS product_name, p.slug AS product_slug, p.image_url,
               p.base_price, p.mrp, p.is_active AS product_active,
               v.sku, v.size, v.color_name, v.color_hex, v.price_override,
               v.stock, v.is_active AS variant_active
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        JOIN product_variants v ON v.id = ci.variant_id
        WHERE ci.cart_id = ?
        ORDER BY ci.id DESC
        """,
        (cart_id,),
    ).fetchall()

    items = []
    subtotal = 0.0
    total_qty = 0
    for r in rows:
        unit_price = float(r["price_override"]) if r["price_override"] is not None else float(r["base_price"])
        line_total = round(unit_price * int(r["quantity"]), 2)
        subtotal += line_total
        total_qty += int(r["quantity"])
        items.append({
            "item_id": r["item_id"],
            "product_id": r["product_id"],
            "variant_id": r["variant_id"],
            "product_name": r["product_name"],
            "product_slug": r["product_slug"],
            "image_url": r["image_url"],
            "sku": r["sku"],
            "size": r["size"],
            "color_name": r["color_name"],
            "color_hex": r["color_hex"],
            "unit_price": unit_price,
            "mrp": float(r["mrp"]),
            "quantity": int(r["quantity"]),
            "line_total": line_total,
            "stock": int(r["stock"]),
            "available": bool(r["product_active"] and r["variant_active"] and int(r["stock"]) >= int(r["quantity"])),
        })

    subtotal = round(subtotal, 2)
    shipping_fee = 0.0 if (subtotal == 0 or subtotal >= free_threshold) else shipping_base
    return {
        "cart_token": cart_token,
        "items": items,
        "item_count": total_qty,
        "subtotal": subtotal,
        "shipping_fee": shipping_fee,
        "free_shipping_threshold": free_threshold,
        "amount_to_free_shipping": round(max(0.0, free_threshold - subtotal), 2),
        "total": round(subtotal + shipping_fee, 2),
    }


def _generate_order_number() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(2).upper()
    return f"FZ04-{date_part}-{rand_part}"


def _serialize_order(conn, order_row) -> dict:
    order = dict(order_row)
    items = rows_to_list(
        conn.execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order["id"],)).fetchall()
    )
    history = rows_to_list(
        conn.execute("SELECT status, note, created_at FROM order_status_history WHERE order_id = ? ORDER BY id", (order["id"],)).fetchall()
    )
    order["items"] = items
    order["history"] = history
    return order


# -------------------- Public Handlers --------------------

def handle_bootstrap() -> tuple[int, dict]:
    with db_session() as conn:
        settings = _get_settings_map(conn)
        categories = rows_to_list(
            conn.execute(
                """
                SELECT c.*, COUNT(p.id) AS product_count
                FROM categories c
                LEFT JOIN products p ON p.category_id = c.id AND p.is_active = 1
                WHERE c.is_active = 1
                GROUP BY c.id
                ORDER BY c.sort_order, c.name
                """
            ).fetchall()
        )
        banners = rows_to_list(
            conn.execute("SELECT * FROM banners WHERE is_active = 1 ORDER BY sort_order, id").fetchall()
        )
        coupons = rows_to_list(
            conn.execute(
                """
                SELECT code, description, discount_type, discount_value, min_order_amount, max_discount_amount
                FROM coupons WHERE is_active = 1 ORDER BY min_order_amount
                """
            ).fetchall()
        )
    return 200, {
        "store": settings,
        "categories": categories,
        "banners": banners,
        "offers": coupons,
        "integrations": Settings.integrations_status(),
    }


def handle_list_products(params: dict[str, list[str]]) -> tuple[int, dict]:
    category = (params.get("category", [""])[0] or "").strip().lower()
    search = (params.get("q", [""])[0] or "").strip()
    sort = (params.get("sort", ["featured"])[0] or "featured").strip().lower()
    size_filter = (params.get("size", [""])[0] or "").strip().upper()
    color_filter = (params.get("color", [""])[0] or "").strip().lower()
    featured_only = (params.get("featured", [""])[0] or "").strip().lower() in ("1", "true")
    in_stock_only = (params.get("in_stock", [""])[0] or "").strip().lower() in ("1", "true")
    min_price = params.get("min_price", [""])[0]
    max_price = params.get("max_price", [""])[0]

    sql = """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        LEFT JOIN categories c ON c.id = p.category_id
        WHERE p.is_active = 1
    """
    args: list = []

    if category and category != "all":
        sql += " AND LOWER(c.slug) = ?"
        args.append(category)
    if featured_only:
        sql += " AND p.is_featured = 1"
    if search:
        like = f"%{search}%"
        sql += " AND (p.name LIKE ? OR p.short_description LIKE ? OR p.description LIKE ? OR p.tags_json LIKE ? OR c.name LIKE ?)"
        args.extend([like, like, like, like, like])
    if min_price:
        try:
            sql += " AND p.base_price >= ?"
            args.append(float(min_price))
        except ValueError:
            pass
    if max_price:
        try:
            sql += " AND p.base_price <= ?"
            args.append(float(max_price))
        except ValueError:
            pass

    order_map = {
        "featured": "p.is_featured DESC, p.created_at DESC",
        "newest": "p.created_at DESC",
        "price_asc": "p.base_price ASC",
        "price_desc": "p.base_price DESC",
        "rating": "p.rating DESC, p.rating_count DESC",
    }
    sql += " ORDER BY " + order_map.get(sort, order_map["featured"])

    with db_session() as conn:
        rows = conn.execute(sql, args).fetchall()
        products = []
        for row in rows:
            prod = _enrich_product(conn, row)
            if in_stock_only and not prod["in_stock"]:
                continue
            if size_filter:
                has_size = any(
                    v["size"].upper() == size_filter and v["is_active"] and v["stock"] > 0
                    for v in prod["variants"]
                )
                if not has_size:
                    continue
            if color_filter:
                has_color = any(
                    color_filter in v["color_name"].lower() and v["is_active"]
                    for v in prod["variants"]
                )
                if not has_color:
                    continue
            products.append(prod)

    return 200, {"products": products, "count": len(products)}


def handle_get_product(identifier: str) -> tuple[int, dict]:
    with db_session() as conn:
        if identifier.isdigit():
            row = conn.execute(
                """
                SELECT p.*, c.name AS category_name, c.slug AS category_slug
                FROM products p
                LEFT JOIN categories c ON c.id = p.category_id
                WHERE p.id = ? AND p.is_active = 1
                """,
                (int(identifier),),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT p.*, c.name AS category_name, c.slug AS category_slug
                FROM products p
                LEFT JOIN categories c ON c.id = p.category_id
                WHERE p.slug = ? AND p.is_active = 1
                """,
                (identifier,),
            ).fetchone()
        if not row:
            return 404, {"error": "Product not found."}
        product = _enrich_product(conn, row)
        related_rows = conn.execute(
            """
            SELECT p.*, c.name AS category_name, c.slug AS category_slug
            FROM products p
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE p.is_active = 1 AND p.id != ?
            ORDER BY (p.category_id = ?) DESC, p.is_featured DESC
            LIMIT 4
            """,
            (product["id"], product["category_id"]),
        ).fetchall()
        related = [_enrich_product(conn, r) for r in related_rows]
    return 200, {"product": product, "related": related}


def handle_get_cart(cart_token: str) -> tuple[int, dict]:
    with db_session() as conn:
        cart_id, token = _get_or_create_cart(conn, cart_token)
        return 200, {"cart": _serialize_cart(conn, cart_id, token)}


def handle_add_cart_item(body: dict) -> tuple[int, dict]:
    variant_id = clean_int(body.get("variant_id"), "variant_id", min_val=1)
    quantity = clean_int(body.get("quantity", 1), "quantity", min_val=1, max_val=20)
    cart_token = str(body.get("cart_token", "")).strip()

    with db_session() as conn:
        v_row = conn.execute(
            """
            SELECT v.*, p.id AS prod_id, p.is_active AS prod_active, p.name AS prod_name
            FROM product_variants v
            JOIN products p ON p.id = v.product_id
            WHERE v.id = ?
            """,
            (variant_id,),
        ).fetchone()
        if not v_row or not v_row["is_active"] or not v_row["prod_active"]:
            return 404, {"error": "Selected product variant is unavailable."}
        available_stock = int(v_row["stock"])
        if available_stock <= 0:
            return 409, {"error": f"{v_row['prod_name']} ({v_row['color_name']} / {v_row['size']}) is currently out of stock."}

        cart_id, token = _get_or_create_cart(conn, cart_token)
        existing = conn.execute(
            "SELECT id, quantity FROM cart_items WHERE cart_id = ? AND variant_id = ?",
            (cart_id, variant_id),
        ).fetchone()
        new_qty = quantity + (int(existing["quantity"]) if existing else 0)
        if new_qty > available_stock:
            return 409, {
                "error": f"Only {available_stock} left in stock for {v_row['color_name']} / {v_row['size']}."
            }
        if existing:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, updated_at = datetime('now') WHERE id = ?",
                (new_qty, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (cart_id, product_id, variant_id, quantity) VALUES (?, ?, ?, ?)",
                (cart_id, v_row["prod_id"], variant_id, new_qty),
            )
        return 200, {"message": "Added to bag.", "cart": _serialize_cart(conn, cart_id, token)}


def handle_update_cart_item(item_id: int, body: dict) -> tuple[int, dict]:
    quantity = clean_int(body.get("quantity"), "quantity", min_val=0, max_val=20)
    cart_token = str(body.get("cart_token", "")).strip()
    if not cart_token:
        return 400, {"error": "cart_token is required."}

    with db_session() as conn:
        cart_row = conn.execute("SELECT id FROM carts WHERE cart_token = ?", (cart_token,)).fetchone()
        if not cart_row:
            return 404, {"error": "Cart not found."}
        cart_id = int(cart_row["id"])
        ci = conn.execute(
            """
            SELECT ci.id, v.stock, v.color_name, v.size
            FROM cart_items ci
            JOIN product_variants v ON v.id = ci.variant_id
            WHERE ci.id = ? AND ci.cart_id = ?
            """,
            (item_id, cart_id),
        ).fetchone()
        if not ci:
            return 404, {"error": "Cart item not found."}
        if quantity == 0:
            conn.execute("DELETE FROM cart_items WHERE id = ?", (item_id,))
        else:
            if quantity > int(ci["stock"]):
                return 409, {"error": f"Only {ci['stock']} available for {ci['color_name']} / {ci['size']}."}
            conn.execute(
                "UPDATE cart_items SET quantity = ?, updated_at = datetime('now') WHERE id = ?",
                (quantity, item_id),
            )
        return 200, {"cart": _serialize_cart(conn, cart_id, cart_token)}


def handle_remove_cart_item(item_id: int, cart_token: str) -> tuple[int, dict]:
    if not cart_token:
        return 400, {"error": "cart_token is required."}
    with db_session() as conn:
        cart_row = conn.execute("SELECT id FROM carts WHERE cart_token = ?", (cart_token,)).fetchone()
        if not cart_row:
            return 404, {"error": "Cart not found."}
        cart_id = int(cart_row["id"])
        conn.execute("DELETE FROM cart_items WHERE id = ? AND cart_id = ?", (item_id, cart_id))
        return 200, {"cart": _serialize_cart(conn, cart_id, cart_token)}


def handle_validate_coupon(body: dict) -> tuple[int, dict]:
    code = clean_str(body.get("code"), "Coupon code", required=True, max_len=40)
    subtotal = float(body.get("subtotal") or 0)
    with db_session() as conn:
        coupon, discount, err = _compute_coupon_discount(conn, code, subtotal)
    if err:
        return 400, {"error": err}
    return 200, {
        "valid": True,
        "code": coupon["code"],
        "description": coupon["description"],
        "discount_amount": discount,
    }


def handle_check_pincode(pincode: str) -> tuple[int, dict]:
    pin = clean_pincode(pincode, "PIN code")
    # Honest delivery estimation based on Hyderabad store origin (500029)
    is_hyd = pin.startswith("500") or pin.startswith("501")
    is_ts_ap = pin[:2] in ("50", "51", "52", "53")
    if is_hyd:
        eta = "1–2 Business Days (Hyderabad Local)"
    elif is_ts_ap:
        eta = "2–4 Business Days (Telangana / AP)"
    else:
        eta = "4–7 Business Days (Pan-India Express)"

    return 200, {
        "pincode": pin,
        "serviceable": True,
        "estimated_delivery": eta,
        "cod_available": True,
        "live_carrier_check": Settings.shiprocket_configured(),
        "note": (
            "Estimated delivery window from our Hyderguda, Hyderabad store."
            if not Settings.shiprocket_configured()
            else "Live Shiprocket serviceability enabled."
        ),
    }


def _resolve_checkout_items(conn, body: dict) -> tuple[list[dict], int | None]:
    """Resolve line items from either server cart_token or explicit items list, always reading live DB price/stock."""
    cart_token = str(body.get("cart_token", "")).strip()
    raw_items = body.get("items")
    cart_id: int | None = None

    requested: list[tuple[int, int]] = []
    if cart_token:
        c_row = conn.execute("SELECT id FROM carts WHERE cart_token = ?", (cart_token,)).fetchone()
        if c_row:
            cart_id = int(c_row["id"])
            c_items = conn.execute(
                "SELECT variant_id, quantity FROM cart_items WHERE cart_id = ?",
                (cart_id,),
            ).fetchall()
            requested = [(int(r["variant_id"]), int(r["quantity"])) for r in c_items]

    if not requested and isinstance(raw_items, list):
        for entry in raw_items:
            v_id = clean_int(entry.get("variant_id"), "variant_id", min_val=1)
            qty = clean_int(entry.get("quantity", 1), "quantity", min_val=1, max_val=20)
            requested.append((v_id, qty))

    if not requested:
        raise ValidationError("Your shopping bag is empty. Add items before checking out.", "items")

    resolved = []
    for variant_id, qty in requested:
        v_row = conn.execute(
            """
            SELECT v.id AS variant_id, v.sku, v.size, v.color_name, v.color_hex,
                   v.price_override, v.stock, v.is_active AS variant_active,
                   v.image_url AS variant_image,
                   p.id AS product_id, p.name AS product_name, p.image_url,
                   p.base_price, p.is_active AS product_active
            FROM product_variants v
            JOIN products p ON p.id = v.product_id
            WHERE v.id = ?
            """,
            (variant_id,),
        ).fetchone()
        if not v_row or not v_row["variant_active"] or not v_row["product_active"]:
            raise ValidationError("One of the items in your bag is no longer available.", "items")
        if int(v_row["stock"]) < qty:
            raise ValidationError(
                f"Insufficient stock for {v_row['product_name']} ({v_row['color_name']} / {v_row['size']}). "
                f"Only {v_row['stock']} left.",
                "stock",
            )
        unit_price = float(v_row["price_override"]) if v_row["price_override"] is not None else float(v_row["base_price"])
        chosen_image = (v_row["variant_image"] or "").strip() or v_row["image_url"]
        resolved.append({
            "product_id": int(v_row["product_id"]),
            "variant_id": int(v_row["variant_id"]),
            "product_name": v_row["product_name"],
            "product_image": chosen_image,
            "sku": v_row["sku"],
            "size": v_row["size"],
            "color_name": v_row["color_name"],
            "color_hex": v_row["color_hex"],
            "unit_price": unit_price,
            "quantity": qty,
            "line_total": round(unit_price * qty, 2),
        })
    return resolved, cart_id


def handle_checkout(body: dict) -> tuple[int, dict]:
    name = clean_str(body.get("customer_name"), "Full Name", required=True, max_len=120)
    phone = clean_indian_phone(body.get("customer_phone"), "Phone Number")
    email = clean_email(body.get("customer_email"), required=False, field="Email")
    address = clean_str(body.get("shipping_address"), "Delivery Address", required=True, max_len=400)
    landmark = clean_str(body.get("landmark"), "Landmark", required=False, max_len=200)
    city = clean_str(body.get("city"), "City", required=True, max_len=100)
    state = clean_str(body.get("state"), "State", required=True, max_len=100)
    pincode = clean_pincode(body.get("pincode"), "PIN code")
    payment_method = clean_str(body.get("payment_method", "cod"), "Payment method", required=True).lower()
    coupon_code = clean_str(body.get("coupon_code", ""), "Coupon code", required=False, max_len=40).upper()
    notes = clean_str(body.get("notes", ""), "Order notes", required=False, max_len=300)

    if payment_method not in ("cod", "razorpay"):
        return 400, {"error": "Payment method must be 'cod' or 'razorpay'."}

    if payment_method == "razorpay" and not Settings.razorpay_configured():
        return 503, {
            "error": (
                "Online payment via Razorpay is not enabled yet because live API credentials "
                "are not configured in .env. Please choose Cash on Delivery or configure Razorpay."
            ),
            "code": "RAZORPAY_NOT_CONFIGURED",
            "configured": False,
        }

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        settings = _get_settings_map(conn)
        if payment_method == "cod" and settings.get("cod_enabled", "true").lower() not in ("true", "1", "yes"):
            return 400, {"error": "Cash on Delivery is currently disabled by the store."}

        items, cart_id = _resolve_checkout_items(conn, body)
        subtotal = round(sum(i["line_total"] for i in items), 2)

        coupon_obj = None
        discount_amount = 0.0
        if coupon_code:
            coupon_obj, discount_amount, c_err = _compute_coupon_discount(conn, coupon_code, subtotal)
            if c_err:
                return 400, {"error": c_err}

        after_discount = max(0.0, subtotal - discount_amount)
        free_threshold = float(settings.get("free_shipping_threshold", "1499"))
        base_shipping = float(settings.get("shipping_fee", "99"))
        shipping_fee = 0.0 if after_discount >= free_threshold else base_shipping
        cod_fee = float(settings.get("cod_fee", "0")) if payment_method == "cod" else 0.0
        total_amount = round(after_discount + shipping_fee + cod_fee, 2)

        # Upsert customer record
        existing_cust = conn.execute("SELECT id FROM customers WHERE phone = ?", (phone,)).fetchone()
        if existing_cust:
            cust_id = int(existing_cust["id"])
            conn.execute(
                """
                UPDATE customers
                SET name = ?, email = CASE WHEN ? != '' THEN ? ELSE email END,
                    default_address = ?, city = ?, state = ?, pincode = ?,
                    total_orders = total_orders + 1,
                    total_spent = total_spent + ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (name, email, email, address, city, state, pincode, total_amount, cust_id),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO customers (name, phone, email, default_address, city, state, pincode, total_orders, total_spent)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (name, phone, email, address, city, state, pincode, total_amount),
            )
            cust_id = int(cur.lastrowid)

        order_number = _generate_order_number()
        razorpay_order_data = None
        razorpay_order_id = ""

        if payment_method == "razorpay":
            razorpay_order_data = razorpay_service.create_order(
                amount_inr=total_amount,
                receipt=order_number,
                notes={"store": Settings.STORE_NAME, "customer_phone": phone},
            )
            razorpay_order_id = razorpay_order_data.get("id", "")

        cur = conn.execute(
            """
            INSERT INTO orders (
                order_number, customer_id, customer_name, customer_phone, customer_email,
                shipping_address, landmark, city, state, pincode,
                subtotal, discount_amount, coupon_code, shipping_fee, total_amount,
                payment_method, payment_status, order_status, razorpay_order_id, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'placed', ?, ?)
            """,
            (
                order_number, cust_id, name, phone, email,
                address, landmark, city, state, pincode,
                subtotal, discount_amount, coupon_obj["code"] if coupon_obj else "",
                shipping_fee + cod_fee, total_amount,
                payment_method, razorpay_order_id, notes,
            ),
        )
        order_id = int(cur.lastrowid)

        for item in items:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, variant_id, product_name, product_image, sku,
                    size, color_name, color_hex, unit_price, quantity, line_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id, item["product_id"], item["variant_id"], item["product_name"],
                    item["product_image"], item["sku"], item["size"], item["color_name"],
                    item["color_hex"], item["unit_price"], item["quantity"], item["line_total"],
                ),
            )
            # Atomic decrement; guarded so stock can never drop below zero
            upd = conn.execute(
                "UPDATE product_variants SET stock = stock - ?, updated_at = datetime('now') WHERE id = ? AND stock >= ?",
                (item["quantity"], item["variant_id"], item["quantity"]),
            )
            if upd.rowcount != 1:
                raise ValidationError(f"Stock changed for {item['product_name']}. Please try again.", "stock")

        if coupon_obj:
            conn.execute(
                "UPDATE coupons SET used_count = used_count + 1, updated_at = datetime('now') WHERE id = ?",
                (coupon_obj["id"],),
            )

        conn.execute(
            "INSERT INTO order_status_history (order_id, status, note) VALUES (?, 'placed', ?)",
            (order_id, f"Order placed via {'Cash on Delivery' if payment_method == 'cod' else 'Razorpay (awaiting payment)'}."),
        )

        # Clear cart for COD immediately; for Razorpay keep items until payment verified or order confirmed
        if cart_id is not None and payment_method == "cod":
            conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))

        order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        serialized = _serialize_order(conn, order_row)

    response = {"message": "Order placed successfully!", "order": serialized}
    if razorpay_order_data:
        response["razorpay"] = {
            "key_id": Settings.RAZORPAY_KEY_ID,
            "order_id": razorpay_order_data["id"],
            "amount": razorpay_order_data["amount"],
            "currency": razorpay_order_data["currency"],
        }
    return 201, response


def handle_razorpay_verify(body: dict) -> tuple[int, dict]:
    if not Settings.razorpay_configured():
        return 503, {
            "error": "Razorpay is not configured on this server.",
            "code": "RAZORPAY_NOT_CONFIGURED",
        }
    order_number = clean_str(body.get("order_number"), "order_number", required=True)
    rzp_order_id = clean_str(body.get("razorpay_order_id"), "razorpay_order_id", required=True)
    rzp_payment_id = clean_str(body.get("razorpay_payment_id"), "razorpay_payment_id", required=True)
    rzp_signature = clean_str(body.get("razorpay_signature"), "razorpay_signature", required=True)
    cart_token = str(body.get("cart_token", "")).strip()

    is_valid = razorpay_service.verify_payment_signature(rzp_order_id, rzp_payment_id, rzp_signature)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO payment_events (provider, event_type, external_id, order_number, payload_json, signature_valid)
            VALUES ('razorpay', 'payment.verify', ?, ?, ?, ?)
            """,
            (rzp_payment_id, order_number, json.dumps(body), 1 if is_valid else 0),
        )
        if not is_valid:
            conn.execute(
                "UPDATE orders SET payment_status = 'failed', updated_at = datetime('now') WHERE order_number = ?",
                (order_number,),
            )
            return 400, {"error": "Payment signature verification failed.", "verified": False}

        row = conn.execute(
            "SELECT * FROM orders WHERE order_number = ? AND razorpay_order_id = ?",
            (order_number, rzp_order_id),
        ).fetchone()
        if not row:
            return 404, {"error": "Matching order not found."}

        conn.execute(
            """
            UPDATE orders
            SET payment_status = 'paid', order_status = 'confirmed',
                razorpay_payment_id = ?, razorpay_signature = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (rzp_payment_id, rzp_signature, row["id"]),
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, status, note) VALUES (?, 'confirmed', ?)",
            (row["id"], f"Razorpay payment verified ({rzp_payment_id})."),
        )
        if cart_token:
            c_row = conn.execute("SELECT id FROM carts WHERE cart_token = ?", (cart_token,)).fetchone()
            if c_row:
                conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (c_row["id"],))
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return 200, {"verified": True, "order": _serialize_order(conn, updated)}


def handle_razorpay_webhook(raw_body: bytes, signature: str) -> tuple[int, dict]:
    if not Settings.razorpay_webhook_configured():
        return 503, {
            "error": "Razorpay webhook secret is not configured in .env.",
            "code": "RAZORPAY_WEBHOOK_NOT_CONFIGURED",
        }
    valid = razorpay_service.verify_webhook_signature(raw_body, signature)
    payload_text = raw_body.decode("utf-8", errors="replace")
    try:
        payload = json.loads(payload_text)
    except Exception:
        payload = {}
    event_type = payload.get("event", "unknown")
    pay_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    rzp_order_id = pay_entity.get("order_id", "")
    rzp_payment_id = pay_entity.get("id", "")

    with db_session() as conn:
        order_row = None
        if rzp_order_id:
            order_row = conn.execute(
                "SELECT * FROM orders WHERE razorpay_order_id = ?", (rzp_order_id,)
            ).fetchone()
        conn.execute(
            """
            INSERT INTO payment_events (provider, event_type, external_id, order_number, payload_json, signature_valid)
            VALUES ('razorpay', ?, ?, ?, ?, ?)
            """,
            (event_type, rzp_payment_id, order_row["order_number"] if order_row else "", payload_text, 1 if valid else 0),
        )
        if not valid:
            return 400, {"error": "Invalid webhook signature."}

        if order_row and event_type in ("payment.captured", "order.paid"):
            conn.execute(
                """
                UPDATE orders
                SET payment_status = 'paid',
                    order_status = CASE WHEN order_status = 'placed' THEN 'confirmed' ELSE order_status END,
                    razorpay_payment_id = CASE WHEN ? != '' THEN ? ELSE razorpay_payment_id END,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (rzp_payment_id, rzp_payment_id, order_row["id"]),
            )
            conn.execute(
                "INSERT INTO order_status_history (order_id, status, note) VALUES (?, 'confirmed', ?)",
                (order_row["id"], f"Webhook {event_type} verified."),
            )
        elif order_row and event_type == "payment.failed":
            conn.execute(
                "UPDATE orders SET payment_status = 'failed', updated_at = datetime('now') WHERE id = ?",
                (order_row["id"],),
            )
    return 200, {"ok": True}


def handle_track_order(order_number: str, phone: str = "") -> tuple[int, dict]:
    num = (order_number or "").strip().upper()
    if not num:
        return 400, {"error": "Order number is required."}
    with db_session() as conn:
        row = conn.execute("SELECT * FROM orders WHERE UPPER(order_number) = ?", (num,)).fetchone()
        if not row:
            return 404, {"error": f"No order found with number '{num}'."}
        if phone:
            cleaned = clean_indian_phone(phone, "Phone")
            if row["customer_phone"] != cleaned:
                return 403, {"error": "Phone number does not match this order."}
        order = _serialize_order(conn, row)
        # Hide raw full address unless phone verified
        if not phone:
            order["shipping_address"] = "Verified on phone lookup"
            order["customer_email"] = ""

    tracking_live = None
    if order.get("awb_code") and Settings.shiprocket_configured():
        try:
            tracking_live = shiprocket_service.track_awb(order["awb_code"])
        except Exception as exc:
            tracking_live = {"error": str(exc)}

    return 200, {"order": order, "live_tracking": tracking_live}


def handle_orders_by_phone(phone: str) -> tuple[int, dict]:
    cleaned = clean_indian_phone(phone, "Phone")
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC LIMIT 25",
            (cleaned,),
        ).fetchall()
        orders = [_serialize_order(conn, r) for r in rows]
    return 200, {"orders": orders}
