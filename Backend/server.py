"""Main threaded HTTP server & router for FashionZone 04 – Mens Wear."""
from __future__ import annotations

import json
import mimetypes
import re
import sqlite3
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from API import admin_routes, public_routes
from API.validation import ValidationError
from Authentication.middleware import require_admin
from Authentication.security import cleanup_expired_sessions
from Backend.config import ADMIN_DIR, ASSETS_DIR, FRONTEND_DIR, Settings
from Database.seed import seed_database
from Payment.razorpay_service import RazorpayAPIError, RazorpayNotConfiguredError
from Shipping.shiprocket_service import ShiprocketAPIError, ShiprocketNotConfiguredError

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/svg+xml", ".svg")


class FashionZoneHandler(BaseHTTPRequestHandler):
    server_version = "FashionZone04/1.0"

    def log_message(self, format: str, *args) -> None:
        if Settings.APP_ENV != "test":
            print(f"[FZ04] {self.address_string()} - {format % args}")

    # -------------------- Helpers --------------------

    def _set_common_headers(self, extra_headers: dict | None = None) -> None:
        origin = self.headers.get("Origin", "")
        if origin and (origin in Settings.CORS_ALLOWED_ORIGINS or Settings.APP_ENV == "development"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Vary", "Origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)

    def _send_json(self, status: int, payload: dict, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._set_common_headers(extra_headers)
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, text: str, content_type: str = "text/plain; charset=utf-8", extra_headers: dict | None = None) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._set_common_headers(extra_headers)
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, base_dir: Path, rel_path: str) -> None:
        clean_rel = unquote(rel_path).lstrip("/")
        if ".." in clean_rel.split("/"):
            self._send_json(403, {"error": "Forbidden path."})
            return
        candidate = (base_dir / clean_rel).resolve()
        try:
            candidate.relative_to(base_dir.resolve())
        except ValueError:
            self._send_json(403, {"error": "Forbidden path."})
            return
        if not candidate.is_file():
            self._send_json(404, {"error": "Asset not found."})
            return
        mime, _ = mimetypes.guess_type(str(candidate))
        data = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache" if candidate.suffix in (".html", ".js", ".css") else "public, max-age=86400")
        self._set_common_headers()
        self.end_headers()
        self.wfile.write(data)

    def _read_raw_body(self, max_bytes: int = 8 * 1024 * 1024) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > max_bytes:
            raise ValidationError("Request payload exceeds allowed size limit.")
        return self.rfile.read(length) if length > 0 else b""

    def _read_json(self) -> dict:
        raw = self._read_raw_body()
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValidationError("Invalid JSON request body.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def _client_ip(self) -> str:
        forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return forwarded or self.client_address[0]

    # -------------------- HTTP Methods --------------------

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._set_common_headers({
            "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Razorpay-Signature",
        })
        self.end_headers()

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    # -------------------- Dispatcher --------------------

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        try:
            if path.startswith("/api/"):
                self._handle_api(method, path, params)
                return

            if method != "GET":
                self._send_json(405, {"error": "Method not allowed."})
                return

            # Static asset routes
            if path.startswith("/assets/"):
                self._serve_file(ASSETS_DIR, path[len("/assets/"):])
                return

            # Admin Panel static routes
            if path == "/admin" or path == "/admin/":
                self._serve_file(ADMIN_DIR, "index.html")
                return
            if path.startswith("/admin/"):
                sub = path[len("/admin/"):]
                if (ADMIN_DIR / sub).is_file():
                    self._serve_file(ADMIN_DIR, sub)
                else:
                    self._serve_file(ADMIN_DIR, "index.html")
                return

            # Customer Frontend static routes
            if path in ("/", "/index.html"):
                self._serve_file(FRONTEND_DIR, "index.html")
                return
            sub = path.lstrip("/")
            if (FRONTEND_DIR / sub).is_file():
                self._serve_file(FRONTEND_DIR, sub)
                return
            self._serve_file(FRONTEND_DIR, "index.html")

        except ValidationError as exc:
            self._send_json(400, {"error": exc.message, "field": exc.field})
        except (RazorpayNotConfiguredError, ShiprocketNotConfiguredError) as exc:
            self._send_json(503, {"error": str(exc), "configured": False})
        except (RazorpayAPIError, ShiprocketAPIError) as exc:
            self._send_json(502, {"error": str(exc)})
        except sqlite3.IntegrityError as exc:
            msg = str(exc)
            if "UNIQUE constraint" in msg:
                self._send_json(409, {"error": "A record with that unique value (SKU, code, slug, or email) already exists."})
            else:
                self._send_json(400, {"error": f"Database constraint error: {msg}"})
        except Exception:
            if Settings.APP_ENV != "production":
                traceback.print_exc()
            self._send_json(500, {"error": "An internal server error occurred. Please check server logs."})

    def _handle_api(self, method: str, path: str, params: dict[str, list[str]]) -> None:
        # Health check
        if method == "GET" and path == "/api/health":
            self._send_json(200, {
                "status": "ok",
                "service": "FashionZone 04 E-Commerce API",
                "integrations": Settings.integrations_status(),
            })
            return

        # -------- Public Storefront APIs --------
        if method == "GET" and path == "/api/bootstrap":
            s, d = public_routes.handle_bootstrap()
            self._send_json(s, d)
            return

        if method == "GET" and path == "/api/products":
            s, d = public_routes.handle_list_products(params)
            self._send_json(s, d)
            return

        m = re.fullmatch(r"/api/products/([^/]+)", path)
        if method == "GET" and m:
            s, d = public_routes.handle_get_product(unquote(m.group(1)))
            self._send_json(s, d)
            return

        if method == "GET" and path == "/api/cart":
            cart_token = params.get("cart_token", [""])[0]
            s, d = public_routes.handle_get_cart(cart_token)
            self._send_json(s, d)
            return

        if method == "POST" and path == "/api/cart/items":
            s, d = public_routes.handle_add_cart_item(self._read_json())
            self._send_json(s, d)
            return

        m = re.fullmatch(r"/api/cart/items/(\d+)", path)
        if m:
            item_id = int(m.group(1))
            if method in ("PUT", "PATCH"):
                s, d = public_routes.handle_update_cart_item(item_id, self._read_json())
                self._send_json(s, d)
                return
            if method == "DELETE":
                cart_token = params.get("cart_token", [""])[0]
                s, d = public_routes.handle_remove_cart_item(item_id, cart_token)
                self._send_json(s, d)
                return

        if method == "POST" and path == "/api/coupons/validate":
            s, d = public_routes.handle_validate_coupon(self._read_json())
            self._send_json(s, d)
            return

        m = re.fullmatch(r"/api/pincode/(\d+)", path)
        if method == "GET" and m:
            s, d = public_routes.handle_check_pincode(m.group(1))
            self._send_json(s, d)
            return

        if method == "POST" and path == "/api/checkout":
            s, d = public_routes.handle_checkout(self._read_json())
            self._send_json(s, d)
            return

        if method == "POST" and path == "/api/payments/razorpay/verify":
            s, d = public_routes.handle_razorpay_verify(self._read_json())
            self._send_json(s, d)
            return

        if method == "POST" and path == "/api/payments/razorpay/webhook":
            raw = self._read_raw_body()
            sig = self.headers.get("X-Razorpay-Signature", "")
            s, d = public_routes.handle_razorpay_webhook(raw, sig)
            self._send_json(s, d)
            return

        if method == "GET" and path == "/api/orders/track":
            order_no = params.get("order_number", [""])[0]
            phone = params.get("phone", [""])[0]
            s, d = public_routes.handle_track_order(order_no, phone)
            self._send_json(s, d)
            return

        if method == "GET" and path == "/api/orders/by-phone":
            phone = params.get("phone", [""])[0]
            s, d = public_routes.handle_orders_by_phone(phone)
            self._send_json(s, d)
            return

        # -------- Admin Auth Routes --------
        if method == "POST" and path == "/api/admin/login":
            s, d, h = admin_routes.handle_admin_login(self._read_json(), self.headers, self._client_ip())
            self._send_json(s, d, h)
            return

        if method == "POST" and path == "/api/admin/logout":
            s, d, h = admin_routes.handle_admin_logout(self.headers)
            self._send_json(s, d, h)
            return

        # -------- Protected Admin APIs --------
        if path.startswith("/api/admin/"):
            admin, err = require_admin(self.headers)
            if not admin:
                self._send_json(401, {"error": err})
                return

            if method == "GET" and path == "/api/admin/me":
                s, d = admin_routes.handle_admin_me(admin)
                self._send_json(s, d)
                return

            if path == "/api/admin/account" and method in ("PUT", "PATCH"):
                s, d = admin_routes.handle_update_admin_account(admin, self._read_json())
                self._send_json(s, d)
                return

            if method == "GET" and path == "/api/admin/dashboard":
                s, d = admin_routes.handle_dashboard()
                self._send_json(s, d)
                return

            # Categories
            if path == "/api/admin/categories":
                if method == "GET":
                    s, d = admin_routes.handle_list_categories()
                elif method == "POST":
                    s, d = admin_routes.handle_create_category(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/categories/(\d+)", path)
            if m:
                cid = int(m.group(1))
                if method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_category(cid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_category(cid)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Products
            if path == "/api/admin/products":
                if method == "GET":
                    s, d = admin_routes.handle_list_products()
                elif method == "POST":
                    s, d = admin_routes.handle_create_product(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/products/(\d+)", path)
            if m:
                pid = int(m.group(1))
                if method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_product(pid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_product(pid)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Variants / Inventory
            if path == "/api/admin/variants":
                if method == "GET":
                    s, d = admin_routes.handle_list_variants(params)
                elif method == "POST":
                    s, d = admin_routes.handle_create_variant(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/variants/(\d+)", path)
            if m:
                vid = int(m.group(1))
                if method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_variant(vid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_variant(vid)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Orders
            if method == "GET" and path == "/api/admin/orders":
                s, d = admin_routes.handle_list_orders(params)
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/orders/(\d+)/shiprocket", path)
            if method == "POST" and m:
                s, d = admin_routes.handle_push_shiprocket(int(m.group(1)))
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/orders/(\d+)", path)
            if m:
                oid = int(m.group(1))
                if method == "GET":
                    s, d = admin_routes.handle_get_order(oid)
                elif method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_order(oid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_order(oid, params)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Customers
            if method == "GET" and path == "/api/admin/customers":
                s, d = admin_routes.handle_list_customers(params)
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/customers/(\d+)", path)
            if m:
                cid = int(m.group(1))
                if method == "DELETE":
                    s, d = admin_routes.handle_delete_customer(cid, params)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Coupons
            if path == "/api/admin/coupons":
                if method == "GET":
                    s, d = admin_routes.handle_list_coupons()
                elif method == "POST":
                    s, d = admin_routes.handle_create_coupon(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/coupons/(\d+)", path)
            if m:
                cid = int(m.group(1))
                if method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_coupon(cid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_coupon(cid)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Banners
            if path == "/api/admin/banners":
                if method == "GET":
                    s, d = admin_routes.handle_list_banners()
                elif method == "POST":
                    s, d = admin_routes.handle_create_banner(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            m = re.fullmatch(r"/api/admin/banners/(\d+)", path)
            if m:
                bid = int(m.group(1))
                if method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_banner(bid, self._read_json())
                elif method == "DELETE":
                    s, d = admin_routes.handle_delete_banner(bid)
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            # Reports & CSV Export
            if method == "GET" and path == "/api/admin/reports":
                s, d = admin_routes.handle_reports(params)
                self._send_json(s, d)
                return

            if method == "GET" and path == "/api/admin/reports/orders.csv":
                s, csv_text = admin_routes.handle_export_orders_csv()
                self._send_text(s, csv_text, "text/csv; charset=utf-8", {
                    "Content-Disposition": 'attachment; filename="fashionzone04-orders-report.csv"'
                })
                return

            # Settings
            if path == "/api/admin/settings":
                if method == "GET":
                    s, d = admin_routes.handle_get_settings()
                elif method in ("PUT", "PATCH"):
                    s, d = admin_routes.handle_update_settings(self._read_json())
                else:
                    self._send_json(405, {"error": "Method not allowed."})
                    return
                self._send_json(s, d)
                return

            if method == "POST" and path == "/api/admin/settings/test-email":
                s, d = admin_routes.handle_send_test_email(self._read_json())
                self._send_json(s, d)
                return

            # Uploads & Backup
            if method == "POST" and path == "/api/admin/upload":
                s, d = admin_routes.handle_upload_image(self._read_json())
                self._send_json(s, d)
                return

            if method == "POST" and path == "/api/admin/backup":
                s, d = admin_routes.handle_create_backup()
                self._send_json(s, d)
                return

        self._send_json(404, {"error": f"Endpoint not found: {method} {path}"})


def run_server(host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    seed_database()
    cleanup_expired_sessions()
    bind_host = host or Settings.HOST
    bind_port = port if port is not None else Settings.PORT
    server = ThreadingHTTPServer((bind_host, bind_port), FashionZoneHandler)
    return server


if __name__ == "__main__":
    srv = run_server()
    print("=" * 64)
    print(f"  FashionZone 04 – Mens Wear E-Commerce Server Running")
    print(f"  Customer Storefront : http://{Settings.HOST}:{Settings.PORT}/")
    print(f"  Admin Panel         : http://{Settings.HOST}:{Settings.PORT}/admin")
    print(f"  Health & Status API : http://{Settings.HOST}:{Settings.PORT}/api/health")
    print(f"  Razorpay Configured : {Settings.razorpay_configured()}")
    print(f"  Shiprocket Config   : {Settings.shiprocket_configured()}")
    print("=" * 64)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down FashionZone 04 server...")
        srv.server_close()
