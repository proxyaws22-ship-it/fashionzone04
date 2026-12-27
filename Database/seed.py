"""Database initializer and seed script for FashionZone 04 – Mens Wear."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from Authentication.security import hash_password
from Backend.config import Settings
from Database.db import db_session, init_schema

DEFAULT_SETTINGS = {
    "store_name": Settings.STORE_NAME,
    "store_tagline": Settings.STORE_TAGLINE,
    "phone": Settings.STORE_PHONE,
    "whatsapp": "919347625946",
    "instagram": Settings.STORE_INSTAGRAM,
    "email": "orders@fashionzone04.in",
    "address": Settings.STORE_ADDRESS,
    "city": "Hyderabad",
    "state": "Telangana",
    "pincode": "500029",
    "delivery_coverage": "Pan-India Delivery",
    "shipping_fee": "99",
    "free_shipping_threshold": "1499",
    "cod_enabled": "true",
    "cod_fee": "0",
    "announcement_text": "PAN-INDIA DELIVERY · FREE SHIPPING ON ORDERS ABOVE ₹1,499 · USE CODE FZ10 FOR 10% OFF",
}

CATEGORIES = [
    ("Tees & Polos", "tees", "Heavyweight oversized, boxy, and drop-shoulder streetwear tees.", "/assets/images/prod_oversized_tee.jpg", 1),
    ("Shirts", "shirts", "Relaxed linen, Cuban collar, and structured overshirts.", "/assets/images/prod_linen_shirt.jpg", 2),
    ("Bottoms", "bottoms", "Baggy washed denim, parachute cargos, and wide-leg trousers.", "/assets/images/prod_cargo_pants.jpg", 3),
    ("Outerwear", "outerwear", "Zip hoodies, matte bombers, and tailored smart-casual blazers.", "/assets/images/prod_bomber_jacket.jpg", 4),
    ("Co-ord Sets", "co-ords", "Monochrome tonal shirt-and-trouser sets crafted for effortless styling.", "/assets/images/prod_coord_set.jpg", 5),
]

# (category_slug, name, slug, sku_prefix, short_desc, description, fabric_care, fit_note, base_price, mrp, image_url, gallery, tags, featured, is_new, rating, rating_count, colors, sizes_stock)
PRODUCTS = [
    (
        "tees",
        "Heavyweight Boxy Oversized Tee",
        "heavyweight-boxy-oversized-tee",
        "FZ-TEE-01",
        "260 GSM combed cotton drop-shoulder tee built for everyday structure.",
        "Cut in our signature boxy silhouette from ultra-dense 260 GSM ringspun cotton. Finished with a wide ribbed collar that never loses shape and subtle double-needle hems for clean drape on every body type.",
        "100% Combed Cotton · 260 GSM · Machine wash cold inside out · Do not tumble dry",
        "Relaxed oversized fit. Stick to your true size for the intended drop-shoulder look.",
        899,
        1499,
        "/assets/images/prod_oversized_tee.jpg",
        ["/assets/images/prod_oversized_tee.jpg", "/assets/images/look_2.jpg"],
        ["Drop 01", "Bestseller", "260 GSM"],
        1,
        1,
        4.8,
        142,
        [("Obsidian Black", "#141619"), ("Slate Charcoal", "#3A4048"), ("Steel Blue", "#4F7FAE")],
        {"S": 14, "M": 22, "L": 18, "XL": 12, "XXL": 6},
    ),
    (
        "shirts",
        "Midnight Cuban Collar Linen Shirt",
        "midnight-cuban-collar-linen-shirt",
        "FZ-SHT-02",
        "Breathable European-blend linen shirt with a sharp open camp collar.",
        "Engineered for Hyderabad summers and late-night city edits. Lightweight cotton-linen weave drapes cleanly without clinging, paired with tonal matte buttons and a straight hem you can wear tucked or open over a tee.",
        "55% Linen / 45% Cotton · Breathable weave · Gentle cold wash · Steam lightly",
        "Relaxed straight fit. Size down for a closer tailored fit.",
        1399,
        2299,
        "/assets/images/prod_linen_shirt.jpg",
        ["/assets/images/prod_linen_shirt.jpg", "/assets/images/hero_main.jpg"],
        ["Summer Edit", "New"],
        1,
        1,
        4.7,
        89,
        [("Midnight Navy", "#1B263B"), ("Bone Ivory", "#E8E3DC"), ("Charcoal", "#2B2E33")],
        {"S": 10, "M": 16, "L": 15, "XL": 9, "XXL": 5},
    ),
    (
        "bottoms",
        "Tactical Parachute Cargo Pant",
        "tactical-parachute-cargo-pant",
        "FZ-BTM-03",
        "Jet-black wide-leg multi-pocket cargo trousers with articulated knees.",
        "A core FashionZone 04 staple featuring gusseted thigh cargo pockets, adjustable drawcord hems, and crisp matte cotton-nylon twill that holds volume without stiffness.",
        "Cotton Twill Blend · Matte finish · Wash dark colors separately",
        "Wide relaxed fit with cinchable ankle toggles.",
        1699,
        2799,
        "/assets/images/prod_cargo_pants.jpg",
        ["/assets/images/prod_cargo_pants.jpg", "/assets/images/look_1.jpg"],
        ["Drop 01", "Streetwear"],
        1,
        1,
        4.9,
        176,
        [("Jet Black", "#111214"), ("Olive Ash", "#4A5248"), ("Slate Grey", "#555B64")],
        {"S": 9, "M": 17, "L": 20, "XL": 11, "XXL": 4},
    ),
    (
        "bottoms",
        "Vintage Wash Baggy Denim Jeans",
        "vintage-wash-baggy-denim-jeans",
        "FZ-BTM-04",
        "13 oz acid-washed baggy jeans with clean five-pocket detailing.",
        "Heavyweight non-stretch denim washed down for a lived-in charcoal-indigo fade. Designed with a comfortable mid-rise and generous wide leg that stacks cleanly over sneakers.",
        "100% Cotton Denim · 13 oz · Cold wash separately to preserve wash",
        "True baggy fit. Take your usual waist size.",
        1899,
        2999,
        "/assets/images/prod_baggy_denim.jpg",
        ["/assets/images/prod_baggy_denim.jpg", "/assets/images/look_2.jpg"],
        ["Drop 01", "Denim"],
        1,
        0,
        4.8,
        124,
        [("Washed Indigo", "#3B4F66"), ("Charcoal Fade", "#2D3138")],
        {"S": 12, "M": 19, "L": 14, "XL": 8, "XXL": 3},
    ),
    (
        "outerwear",
        "Archive Heavy Zip Hoodie",
        "archive-heavy-zip-hoodie",
        "FZ-OUT-05",
        "380 GSM brushed fleece boxy zip hoodie with double-layer hood.",
        "Our heaviest fleece layer built for year-round AC comfort and winter layering. Equipped with a brushed metal two-way zipper, dropped sleeves, and kangaroo welt pockets.",
        "80% Cotton / 20% Polyester Fleece · 380 GSM · Wash inside out",
        "Boxy cropped-waist fit. Size up for an ultra-oversized silhouette.",
        2199,
        3499,
        "/assets/images/prod_zip_hoodie.jpg",
        ["/assets/images/prod_zip_hoodie.jpg", "/assets/images/look_1.jpg"],
        ["Drop 01", "Runway"],
        1,
        1,
        4.9,
        98,
        [("Washed Grey", "#5F6368"), ("Obsidian", "#15171A")],
        {"S": 8, "M": 14, "L": 16, "XL": 10, "XXL": 2},
    ),
    (
        "outerwear",
        "Stealth Matte Bomber Jacket",
        "stealth-matte-bomber-jacket",
        "FZ-OUT-06",
        "Water-repellent matte black bomber with minimalist utility sleeve pocket.",
        "Tailored clean without excess branding. Soft satin lining glides effortlessly over tees and hoodies, while structured ribbed collar and cuffs lock in a crisp architectural frame.",
        "Matte Nylon Shell · Soft twill lining · Dry clean or gentle wipe",
        "Regular structured fit. Layer-friendly shoulders.",
        2499,
        3999,
        "/assets/images/prod_bomber_jacket.jpg",
        ["/assets/images/prod_bomber_jacket.jpg", "/assets/images/look_3.jpg"],
        ["Drop 01", "Runway"],
        1,
        1,
        4.8,
        67,
        [("Matte Black", "#101214"), ("Steel Slate", "#384A5E")],
        {"S": 6, "M": 11, "L": 10, "XL": 7, "XXL": 3},
    ),
    (
        "outerwear",
        "Tailored Charcoal Smart Blazer",
        "tailored-charcoal-smart-blazer",
        "FZ-OUT-07",
        "Sharp single-breasted blazer designed to dress up tees or shirts.",
        "Structured shoulders, clean notch lapel, and breathable half-lined interior make this an effortless transition piece from campus events and receptions to evening dinners.",
        "Poly-Viscose Stretch Suiting · Dry clean recommended",
        "Slim-tailored fit. Take one size up if layering over knitwear.",
        3499,
        5999,
        "/assets/images/prod_formal_blazer.jpg",
        ["/assets/images/prod_formal_blazer.jpg"],
        ["Occasion", "Tailored"],
        0,
        0,
        4.7,
        43,
        [("Deep Charcoal", "#26282C"), ("Midnight Black", "#0F1012")],
        {"S": 5, "M": 9, "L": 8, "XL": 5, "XXL": 2},
    ),
    (
        "co-ords",
        "Monochrome Obsidian Co-ord Set",
        "monochrome-obsidian-coord-set",
        "FZ-CRD-08",
        "Matching structured overshirt and relaxed tapered trouser set.",
        "Zero guesswork, maximum presence. Heavyweight textured knit-twill overshirt paired with matching drawstring pleated trousers—engineered to be worn together or styled separately.",
        "Textured Cotton Blend · Gentle wash cold · Hang dry",
        "Modern relaxed fit. Both pieces matched in the selected size.",
        2799,
        4499,
        "/assets/images/prod_coord_set.jpg",
        ["/assets/images/prod_coord_set.jpg", "/assets/images/campaign_look.jpg"],
        ["Set", "Limited"],
        1,
        1,
        4.9,
        112,
        [("Obsidian Black", "#141618"), ("Warm Stone", "#9E978E")],
        {"S": 7, "M": 13, "L": 12, "XL": 6, "XXL": 3},
    ),
]

BANNERS = [
    (
        "Drop 01 · Mens Wear",
        "Streetwear Meets Precision.",
        "Curated menswear essentials crafted for Hyderabad & delivered across India.",
        "/assets/images/hero_main.jpg",
        "Shop Collection",
        "#shop",
        "hero",
        1,
    ),
    (
        "Campaign 02 · Hyderabad",
        "FashionZone After Dark.",
        "Layer-ready outerwear, washed denim & heavy cotton staples.",
        "/assets/images/campaign_look.jpg",
        "Explore Drop",
        "#shop",
        "campaign",
        2,
    ),
    (
        "Limited Offer",
        "Use Code FZ10 For 10% Off First Order",
        "Valid on all orders above ₹999 · Pan-India Delivery & COD available.",
        "/assets/images/prod_coord_set.jpg",
        "Shop Now",
        "#shop",
        "promo_strip",
        3,
    ),
]

COUPONS = [
    ("FZ10", "10% off on orders above ₹999 (max discount ₹500)", "percent", 10, 999, 500, 500, "2027-12-31 23:59:59"),
    ("HYD200", "Flat ₹200 off on orders above ₹1,999", "flat", 200, 1999, None, 250, "2027-12-31 23:59:59"),
    ("WELCOME150", "Flat ₹150 welcome discount on orders above ₹1,299", "flat", 150, 1299, None, 1000, "2027-12-31 23:59:59"),
]


def seed_database(force_demo_orders: bool = True) -> None:
    init_schema()

    with db_session() as conn:
        # 1. Settings
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO store_settings (key, value) VALUES (?, ?)",
                (k, str(v)),
            )

        # 2. Owner admin
        existing_admin = conn.execute(
            "SELECT id FROM admins WHERE LOWER(email) = LOWER(?)",
            (Settings.ADMIN_EMAIL,),
        ).fetchone()
        if not existing_admin:
            conn.execute(
                """
                INSERT INTO admins (name, email, password_hash, role, is_active)
                VALUES (?, ?, ?, 'owner', 1)
                """,
                (Settings.ADMIN_NAME, Settings.ADMIN_EMAIL, hash_password(Settings.ADMIN_PASSWORD)),
            )

        # 3. Categories
        cat_map: dict[str, int] = {}
        for name, slug, desc, img, sort_order in CATEGORIES:
            conn.execute(
                """
                INSERT OR IGNORE INTO categories (name, slug, description, image_url, sort_order, is_active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (name, slug, desc, img, sort_order),
            )
            row = conn.execute("SELECT id FROM categories WHERE slug = ?", (slug,)).fetchone()
            cat_map[slug] = int(row["id"])

        # 4. Products & Variants
        first_variant_rows = []
        for (
            cat_slug, name, slug, sku_prefix, short_desc, description,
            fabric_care, fit_note, base_price, mrp, image_url, gallery,
            tags, featured, is_new, rating, rating_count, colors, sizes_stock
        ) in PRODUCTS:
            existing_prod = conn.execute("SELECT id FROM products WHERE slug = ?", (slug,)).fetchone()
            if existing_prod:
                prod_id = int(existing_prod["id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO products (
                        category_id, name, slug, sku_prefix, short_description, description,
                        fabric_care, fit_note, base_price, mrp, image_url, gallery_json,
                        tags_json, is_featured, is_new_arrival, is_active, rating, rating_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        cat_map.get(cat_slug), name, slug, sku_prefix, short_desc, description,
                        fabric_care, fit_note, base_price, mrp, image_url,
                        json.dumps(gallery), json.dumps(tags), featured, is_new, rating, rating_count,
                    ),
                )
                prod_id = int(cur.lastrowid)

            for c_idx, (color_name, color_hex) in enumerate(colors):
                color_code = "".join(ch for ch in color_name.upper() if ch.isalnum())[:3]
                for size, base_stock in sizes_stock.items():
                    sku = f"{sku_prefix}-{color_code}-{size}"
                    # Vary stock slightly across secondary colors so low-stock alerts feel realistic
                    stock = max(0, base_stock - (c_idx * 2))
                    if sku.endswith("XXL") and c_idx == len(colors) - 1 and prod_id in (5, 7):
                        stock = 0  # Demonstrates authentic out-of-stock variant UX
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO product_variants (
                            product_id, sku, size, color_name, color_hex, price_override, stock, image_url, is_active
                        ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, 1)
                        """,
                        (prod_id, sku, size, color_name, color_hex, stock, image_url),
                    )
                    v_row = conn.execute("SELECT id, sku, size, color_name, color_hex, stock FROM product_variants WHERE sku = ?", (sku,)).fetchone()
                    if v_row and size == "L" and c_idx == 0:
                        first_variant_rows.append((prod_id, name, image_url, base_price, dict(v_row)))

        # 5. Banners
        existing_banners = conn.execute("SELECT COUNT(*) AS cnt FROM banners").fetchone()["cnt"]
        if existing_banners == 0:
            for eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order in BANNERS:
                conn.execute(
                    """
                    INSERT INTO banners (eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (eyebrow, title, subtitle, image_url, cta_label, cta_link, placement, sort_order),
                )

        # 6. Coupons
        for code, desc, d_type, d_val, min_amt, max_disc, limit_cnt, exp in COUPONS:
            conn.execute(
                """
                INSERT OR IGNORE INTO coupons (
                    code, description, discount_type, discount_value, min_order_amount,
                    max_discount_amount, usage_limit, expires_at, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (code, desc, d_type, d_val, min_amt, max_disc, limit_cnt, exp),
            )

        # 7. Seed two sample orders for immediate admin dashboard preview (only when orders table empty)
        existing_orders = conn.execute("SELECT COUNT(*) AS cnt FROM orders").fetchone()["cnt"]
        if force_demo_orders and existing_orders == 0 and len(first_variant_rows) >= 3:
            sample_customers = [
                ("Arjun Reddy", "9848011223", "arjun.reddy@example.com", "Road No. 12, Banjara Hills", "Hyderabad", "Telangana", "500034"),
                ("Kiran Kumar", "9908044556", "kiran.k@example.com", "MVP Colony, Sector 4", "Visakhapatnam", "Andhra Pradesh", "530017"),
            ]
            for idx, (cname, cphone, cemail, caddr, ccity, cstate, cpin) in enumerate(sample_customers):
                p_id, p_name, p_img, p_price, v = first_variant_rows[idx]
                qty = 1 if idx == 0 else 2
                subtotal = float(p_price) * qty
                shipping_fee = 0.0 if subtotal >= 1499 else 99.0
                total = subtotal + shipping_fee
                cur = conn.execute(
                    """
                    INSERT INTO customers (name, phone, email, default_address, city, state, pincode, total_orders, total_spent)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (cname, cphone, cemail, caddr, ccity, cstate, cpin, total),
                )
                cust_id = int(cur.lastrowid)
                order_no = f"FZ04-SAMPLE-00{idx + 1}"
                status = "delivered" if idx == 0 else "confirmed"
                pay_status = "paid" if idx == 0 else "pending"
                cur = conn.execute(
                    """
                    INSERT INTO orders (
                        order_number, customer_id, customer_name, customer_phone, customer_email,
                        shipping_address, city, state, pincode,
                        subtotal, discount_amount, coupon_code, shipping_fee, total_amount,
                        payment_method, payment_status, order_status, courier_name, awb_code, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?, 'cod', ?, ?, ?, ?, ?)
                    """,
                    (
                        order_no, cust_id, cname, cphone, cemail,
                        caddr, ccity, cstate, cpin,
                        subtotal, shipping_fee, total,
                        pay_status, status,
                        "Local Express" if idx == 0 else "",
                        "SAMPLE-AWB-001" if idx == 0 else "",
                        "Seeded sample order for dashboard demonstration.",
                    ),
                )
                order_id = int(cur.lastrowid)
                conn.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, variant_id, product_name, product_image, sku,
                        size, color_name, color_hex, unit_price, quantity, line_total
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id, p_id, v["id"], p_name, p_img, v["sku"],
                        v["size"], v["color_name"], v["color_hex"], p_price, qty, subtotal,
                    ),
                )
                conn.execute(
                    "INSERT INTO order_status_history (order_id, status, note) VALUES (?, 'placed', 'Order placed (sample record).')",
                    (order_id,),
                )
                if status != "placed":
                    conn.execute(
                        "INSERT INTO order_status_history (order_id, status, note) VALUES (?, ?, 'Updated for initial sample view.')",
                        (order_id, status),
                    )


if __name__ == "__main__":
    seed_database()
    print(f"FashionZone 04 database initialized and seeded at: {Settings.DB_PATH}")
    print(f"Default Admin Login: {Settings.ADMIN_EMAIL} / (value from .env ADMIN_PASSWORD)")
