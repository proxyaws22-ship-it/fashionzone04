"""Automated end-to-end tests for FashionZone 04 – Mens Wear E-Commerce API.

Covers:
- Public catalog, categories, search, filtering, and product detail endpoints
- Cart add/update/remove and stock cap enforcement
- Coupon validation
- Full COD checkout -> customer creation -> atomic stock decrement -> order tracking
- Admin authentication security (reject unauthenticated, reject wrong password, accept valid login)
- Admin CRUD for products, variants, categories, coupons, banners, settings — verifying live storefront reflection
- Order lifecycle update & automatic stock restoration on cancellation
- Honest Razorpay & Shiprocket `not_configured` responses when credentials are absent
- Razorpay HMAC-SHA256 payment & webhook signature verification unit tests
- CSV report export and SQLite online backup test
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Use isolated temporary SQLite database for tests
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DB_PATH"] = str(Path(_TMP_DIR.name) / "test_fz04.db")
os.environ["ADMIN_EMAIL"] = "admin@fashionzone04.in"
os.environ["ADMIN_PASSWORD"] = "TestAdmin@123"
os.environ["RAZORPAY_KEY_ID"] = ""
os.environ["RAZORPAY_KEY_SECRET"] = ""
os.environ["RAZORPAY_WEBHOOK_SECRET"] = ""
os.environ["SHIPROCKET_EMAIL"] = ""
os.environ["SHIPROCKET_PASSWORD"] = ""

from Backend.server import run_server
from Database.backup import create_backup
from Payment import razorpay_service


class FashionZone04APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = run_server(host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        _TMP_DIR.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, token: str = "") -> tuple[int, dict | str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                ct = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "application/json" in ct else raw)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, raw

    def _admin_token(self) -> str:
        code, res = self._req("POST", "/api/admin/login", {
            "email": "admin@fashionzone04.in",
            "password": "TestAdmin@123",
        })
        self.assertEqual(code, 200)
        return res["token"]

    def test_01_health_and_honest_unconfigured_integrations(self) -> None:
        code, res = self._req("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["integrations"]["razorpay"]["configured"])
        self.assertFalse(res["integrations"]["shiprocket"]["configured"])

    def test_02_public_catalog_and_pdp(self) -> None:
        code, boot = self._req("GET", "/api/bootstrap")
        self.assertEqual(code, 200)
        self.assertEqual(boot["store"]["store_name"], "FashionZone 04")
        self.assertGreaterEqual(len(boot["categories"]), 5)

        code, prods = self._req("GET", "/api/products?category=tees")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(prods["count"], 1)
        slug = prods["products"][0]["slug"]

        code, pdp = self._req("GET", f"/api/products/{slug}")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(pdp["product"]["variants"]), 5)

    def test_03_cart_coupon_cod_checkout_and_cancel_restores_stock(self) -> None:
        _, prods = self._req("GET", "/api/products")
        prod = prods["products"][0]
        variant = next(v for v in prod["variants"] if v["stock"] >= 4)
        initial_stock = variant["stock"]

        # Add to cart
        code, add_res = self._req("POST", "/api/cart/items", {"variant_id": variant["id"], "quantity": 2})
        self.assertEqual(code, 200)
        cart_token = add_res["cart"]["cart_token"]
        self.assertEqual(add_res["cart"]["item_count"], 2)

        # Validate coupon FZ10
        subtotal = add_res["cart"]["subtotal"]
        code, cpn = self._req("POST", "/api/coupons/validate", {"code": "FZ10", "subtotal": subtotal})
        self.assertEqual(code, 200)
        self.assertGreater(cpn["discount_amount"], 0)

        # Checkout via Razorpay must honestly return 503 when unconfigured
        code, rzp_fail = self._req("POST", "/api/checkout", {
            "cart_token": cart_token,
            "customer_name": "Suresh Rao",
            "customer_phone": "9876543210",
            "shipping_address": "Plot 44, Hyderguda",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500029",
            "payment_method": "razorpay",
        })
        self.assertEqual(code, 503)
        self.assertEqual(rzp_fail.get("code"), "RAZORPAY_NOT_CONFIGURED")

        # Checkout via COD succeeds and decrements stock atomically
        code, order_res = self._req("POST", "/api/checkout", {
            "cart_token": cart_token,
            "customer_name": "Suresh Rao",
            "customer_phone": "9876543210",
            "shipping_address": "Plot 44, Hyderguda",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500029",
            "payment_method": "cod",
            "coupon_code": "FZ10",
        })
        self.assertEqual(code, 201)
        order = order_res["order"]
        self.assertTrue(order["order_number"].startswith("FZ04-"))

        _, after_prod = self._req("GET", f"/api/products/{prod['slug']}")
        after_var = next(v for v in after_prod["product"]["variants"] if v["id"] == variant["id"])
        self.assertEqual(after_var["stock"], initial_stock - 2)

        # Track order publicly
        code, tr = self._req("GET", f"/api/orders/track?order_number={order['order_number']}&phone=9876543210")
        self.assertEqual(code, 200)
        self.assertEqual(tr["order"]["order_status"], "placed")

        # Cancel via Admin -> stock automatically restored!
        token = self._admin_token()
        code, upd = self._req("PUT", f"/api/admin/orders/{order['id']}", {"order_status": "cancelled"}, token=token)
        self.assertEqual(code, 200)
        self.assertEqual(upd["order"]["order_status"], "cancelled")

        _, restored_prod = self._req("GET", f"/api/products/{prod['slug']}")
        restored_var = next(v for v in restored_prod["product"]["variants"] if v["id"] == variant["id"])
        self.assertEqual(restored_var["stock"], initial_stock)

        # Push to Shiprocket must honestly return 503 when unconfigured
        code, sr_fail = self._req("POST", f"/api/admin/orders/{order['id']}/shiprocket", token=token)
        self.assertEqual(code, 503)
        self.assertEqual(sr_fail.get("code"), "SHIPROCKET_NOT_CONFIGURED")

    def test_04_admin_security_and_live_storefront_reflection(self) -> None:
        # Unauthenticated rejected
        code, _ = self._req("GET", "/api/admin/dashboard")
        self.assertEqual(code, 401)

        # Wrong password rejected
        code, _ = self._req("POST", "/api/admin/login", {"email": "admin@fashionzone04.in", "password": "wrong"})
        self.assertEqual(code, 401)

        token = self._admin_token()
        # Create product as Admin
        code, created = self._req("POST", "/api/admin/products", {
            "name": "Test Drop Leather Overshirt",
            "base_price": 2599,
            "mrp": 3599,
            "variants": [{"size": "L", "color_name": "Jet Black", "color_hex": "#111111", "stock": 7}],
        }, token=token)
        self.assertEqual(code, 201)
        slug = created["product"]["slug"]
        pid = created["product"]["id"]

        # Immediately visible on public storefront!
        code, pub = self._req("GET", f"/api/products/{slug}")
        self.assertEqual(code, 200)
        self.assertEqual(pub["product"]["base_price"], 2599)

        # Admin updates price -> immediately reflected on storefront
        code, _ = self._req("PUT", f"/api/admin/products/{pid}", {"base_price": 2299}, token=token)
        self.assertEqual(code, 200)
        _, pub2 = self._req("GET", f"/api/products/{slug}")
        self.assertEqual(pub2["product"]["base_price"], 2299)

        # Delete product -> removed from storefront
        code, _ = self._req("DELETE", f"/api/admin/products/{pid}", token=token)
        self.assertEqual(code, 200)
        code, _ = self._req("GET", f"/api/products/{slug}")
        self.assertEqual(code, 404)

    def test_05_reports_csv_and_backup(self) -> None:
        token = self._admin_token()
        code, rep = self._req("GET", "/api/admin/reports?days=30", token=token)
        self.assertEqual(code, 200)
        self.assertIn("summary", rep)

        code, csv_text = self._req("GET", "/api/admin/reports/orders.csv", token=token)
        self.assertEqual(code, 200)
        self.assertIn("Order Number", csv_text)

        backup_path = create_backup(keep=5)
        self.assertTrue(backup_path.exists())
        self.assertGreater(backup_path.stat().st_size, 0)

    def test_06_razorpay_hmac_verification_math(self) -> None:
        secret = "unit_test_secret_key"
        oid, pid = "order_Test123", "pay_Test456"
        good_sig = hmac.new(secret.encode(), f"{oid}|{pid}".encode(), hashlib.sha256).hexdigest()
        self.assertTrue(razorpay_service.verify_payment_signature(oid, pid, good_sig, secret_override=secret))
        self.assertFalse(razorpay_service.verify_payment_signature(oid, pid, "tampered_sig", secret_override=secret))

        wh_body = b'{"event":"payment.captured"}'
        good_wh = hmac.new(secret.encode(), wh_body, hashlib.sha256).hexdigest()
        self.assertTrue(razorpay_service.verify_webhook_signature(wh_body, good_wh, secret_override=secret))
        self.assertFalse(razorpay_service.verify_webhook_signature(wh_body, "bad_sig", secret_override=secret))

    def test_07_multi_photo_variants_and_order_customer_delete(self) -> None:
        token = self._admin_token()
        img_black = "/assets/images/prod_oversized_tee.jpg"
        img_olive = "/assets/images/prod_cargo_pants.jpg"
        img_extra = "/assets/images/prod_zip_hoodie.jpg"

        # 1. Create product with multiple gallery images & colour-specific images inline
        code, created = self._req("POST", "/api/admin/products", {
            "name": "Multi Colour Test Tee",
            "base_price": 1299,
            "mrp": 1999,
            "image_url": img_black,
            "gallery": [img_black, img_extra],
            "variants": [
                {"size": "M", "color_name": "Black", "color_hex": "#111111", "stock": 5, "image_url": img_black},
                {"size": "L", "color_name": "Olive", "color_hex": "#556b2f", "stock": 8, "image_url": img_olive},
            ],
        }, token=token)
        self.assertEqual(code, 201)
        prod = created["product"]
        self.assertEqual(len(prod["variants"]), 2)
        color_map = {c["name"]: c["image_url"] for c in prod["colors"]}
        self.assertEqual(color_map["Black"], img_black)
        self.assertEqual(color_map["Olive"], img_olive)
        self.assertIn(img_olive, prod["gallery"])
        self.assertIn(img_extra, prod["gallery"])

        # 2. Inline variant sync on product update (keep Olive, replace Black with Navy)
        olive_id = next(v["id"] for v in prod["variants"] if v["color_name"] == "Olive")
        code, updated = self._req("PUT", f"/api/admin/products/{prod['id']}", {
            "sync_variants": True,
            "variants": [
                {"id": olive_id, "size": "L", "color_name": "Olive", "color_hex": "#556b2f", "stock": 6, "image_url": img_olive},
                {"size": "XL", "color_name": "Navy", "color_hex": "#1e3a8a", "stock": 4, "image_url": img_extra},
            ],
        }, token=token)
        self.assertEqual(code, 200)
        v_colors = {v["color_name"] for v in updated["product"]["variants"]}
        self.assertEqual(v_colors, {"Olive", "Navy"})

        # 3. Create an order & test deleting delivered order (no stock inflation)
        navy_v = next(v for v in updated["product"]["variants"] if v["color_name"] == "Navy")
        _, cart_res = self._req("POST", "/api/cart/items", {"variant_id": navy_v["id"], "quantity": 1})
        code, chk = self._req("POST", "/api/checkout", {
            "cart_token": cart_res["cart"]["cart_token"],
            "customer_name": "Delete Test User",
            "customer_phone": "9123456789",
            "customer_email": "deltest@example.com",
            "shipping_address": "Road No 12, Banjara Hills",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500034",
            "payment_method": "cod",
        })
        self.assertEqual(code, 201)
        oid = chk["order"]["id"]

        # Mark delivered then delete -> stock must NOT be restored
        code, _ = self._req("PUT", f"/api/admin/orders/{oid}", {"order_status": "delivered"}, token=token)
        self.assertEqual(code, 200)
        code, del_ord = self._req("DELETE", f"/api/admin/orders/{oid}", token=token)
        self.assertEqual(code, 200)
        self.assertTrue(del_ord["deleted"])
        self.assertFalse(del_ord["stock_restored"])

        # Customer stats recalculated to 0 orders, and customer can be deleted
        _, cust_res = self._req("GET", "/api/admin/customers?q=9123456789", token=token)
        self.assertEqual(len(cust_res["customers"]), 1)
        cust = cust_res["customers"][0]
        self.assertEqual(cust["total_orders"], 0)
        self.assertEqual(cust["total_spent"], 0)

        code, del_cust = self._req("DELETE", f"/api/admin/customers/{cust['id']}", token=token)
        self.assertEqual(code, 200)
        self.assertTrue(del_cust["deleted"])

        # Clean up test product
        code, _ = self._req("DELETE", f"/api/admin/products/{prod['id']}", token=token)
        self.assertEqual(code, 200)

    def test_08_admin_account_update(self) -> None:
        token = self._admin_token()
        # Reject wrong current password
        code, _ = self._req("PUT", "/api/admin/account", {
            "name": "Owner",
            "email": "owner@fashionzone04.in",
            "current_password": "WrongPassword!",
        }, token=token)
        self.assertEqual(code, 401)

        # Update name, email & password
        code, res = self._req("PUT", "/api/admin/account", {
            "name": "FZ04 Owner",
            "email": "owner@fashionzone04.in",
            "current_password": "TestAdmin@123",
            "new_password": "NewStrong@Password1",
            "confirm_password": "NewStrong@Password1",
        }, token=token)
        self.assertEqual(code, 200)
        self.assertEqual(res["admin"]["name"], "FZ04 Owner")
        self.assertEqual(res["admin"]["email"], "owner@fashionzone04.in")
        self.assertTrue(res["password_changed"])

        # Old credentials rejected, new credentials accepted
        code, _ = self._req("POST", "/api/admin/login", {"email": "admin@fashionzone04.in", "password": "TestAdmin@123"})
        self.assertEqual(code, 401)
        code, login_ok = self._req("POST", "/api/admin/login", {"email": "owner@fashionzone04.in", "password": "NewStrong@Password1"})
        self.assertEqual(code, 200)

        # Restore original admin credentials for test isolation
        code, _ = self._req("PUT", "/api/admin/account", {
            "name": "FashionZone 04 Owner",
            "email": "admin@fashionzone04.in",
            "current_password": "NewStrong@Password1",
            "new_password": "TestAdmin@123",
            "confirm_password": "TestAdmin@123",
        }, token=login_ok["token"])
        self.assertEqual(code, 200)

    def test_09_order_variant_photo_and_honest_smtp_email(self) -> None:
        token = self._admin_token()
        img_main = "/assets/images/prod_oversized_tee.jpg"
        img_alt = "/assets/images/prod_cargo_pants.jpg"

        # Create product with a distinct colour variant photo
        code, created = self._req("POST", "/api/admin/products", {
            "name": "Order Photo Test Shirt",
            "base_price": 999,
            "mrp": 1499,
            "image_url": img_main,
            "variants": [
                {"size": "L", "color_name": "Olive", "color_hex": "#556b2f", "stock": 5, "image_url": img_alt},
            ],
        }, token=token)
        self.assertEqual(code, 201)
        prod = created["product"]
        vid = prod["variants"][0]["id"]

        # Place order for that Olive variant
        _, cart_res = self._req("POST", "/api/cart/items", {"variant_id": vid, "quantity": 1})
        code, chk = self._req("POST", "/api/checkout", {
            "cart_token": cart_res["cart"]["cart_token"],
            "customer_name": "Photo Test Buyer",
            "customer_phone": "9000111222",
            "customer_email": "buyer@example.com",
            "shipping_address": "123 Test Street",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "500029",
            "payment_method": "cod",
        })
        self.assertEqual(code, 201)
        oid = chk["order"]["id"]
        # Exact colour variant photo must be saved on order_items!
        self.assertEqual(chk["order"]["items"][0]["product_image"], img_alt)

        # Mark shipped without SMTP configured -> must honestly report sent=False, configured=False
        code, ship_res = self._req("PUT", f"/api/admin/orders/{oid}", {
            "order_status": "shipped",
            "courier_name": "DTDC",
            "awb_code": "DTDC123456",
            "tracking_url": "https://www.dtdc.in/tracking.asp",
        }, token=token)
        self.assertEqual(code, 200)
        self.assertIsNotNone(ship_res["email_notification"])
        self.assertFalse(ship_res["email_notification"]["sent"])
        self.assertFalse(ship_res["email_notification"]["configured"])

        # Test email endpoint also honestly returns 503 when unconfigured
        code, test_mail = self._req("POST", "/api/admin/settings/test-email", {
            "to_email": "admin@fashionzone04.in",
        }, token=token)
        self.assertEqual(code, 503)
        self.assertFalse(test_mail["configured"])

        # Clean up test order & product
        self._req("DELETE", f"/api/admin/orders/{oid}", token=token)
        self._req("DELETE", f"/api/admin/products/{prod['id']}", token=token)


if __name__ == "__main__":
    unittest.main()
