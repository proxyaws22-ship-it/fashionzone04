"""Shiprocket Courier & Tracking integration for FashionZone 04.

HONEST INTEGRATION GUARANTEE:
- Without SHIPROCKET_EMAIL / SHIPROCKET_PASSWORD in `.env`, this module NEVER fakes
  a courier booking or live AWB. It explicitly raises ShiprocketNotConfiguredError.
- Manual courier & tracking entry remains available inside the Admin Orders module.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from Backend.config import Settings

SHIPROCKET_BASE = "https://apiv2.shiprocket.in/v1/external"

_TOKEN_CACHE: dict[str, object] = {"token": "", "expires_at": 0.0}


class ShiprocketNotConfiguredError(RuntimeError):
    pass


class ShiprocketAPIError(RuntimeError):
    pass


def get_status() -> dict:
    return {
        "configured": Settings.shiprocket_configured(),
        "pickup_location": Settings.SHIPROCKET_PICKUP_LOCATION,
        "pickup_pincode": Settings.SHIPROCKET_PICKUP_PINCODE,
        "message": (
            "Shiprocket credentials are configured."
            if Settings.shiprocket_configured()
            else "Shiprocket credentials are not configured in .env. Use manual courier/AWB entry until ready."
        ),
    }


def _http_json(url: str, method: str = "GET", payload: dict | None = None, token: str = "") -> dict:
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "FashionZone04-Ecommerce/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url=url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise ShiprocketAPIError(f"Shiprocket API error (HTTP {exc.code}): {body[:300]}") from exc
    except Exception as exc:
        raise ShiprocketAPIError(f"Failed to connect to Shiprocket API: {exc}") from exc


def authenticate() -> str:
    if not Settings.shiprocket_configured():
        raise ShiprocketNotConfiguredError(
            "Shiprocket credentials (SHIPROCKET_EMAIL, SHIPROCKET_PASSWORD) are not configured in .env."
        )
    now = time.time()
    cached_token = str(_TOKEN_CACHE.get("token", ""))
    if cached_token and now < float(_TOKEN_CACHE.get("expires_at", 0.0)):
        return cached_token

    result = _http_json(
        f"{SHIPROCKET_BASE}/auth/login",
        method="POST",
        payload={
            "email": Settings.SHIPROCKET_EMAIL,
            "password": Settings.SHIPROCKET_PASSWORD,
        },
    )
    token = result.get("token", "")
    if not token:
        raise ShiprocketAPIError("Shiprocket login succeeded without returning a token.")
    _TOKEN_CACHE["token"] = token
    # Shiprocket tokens are valid ~10 days; cache for 24h safely
    _TOKEN_CACHE["expires_at"] = now + 86400
    return token


def create_shipment_order(order: dict, items: list[dict]) -> dict:
    token = authenticate()
    name_parts = (order.get("customer_name") or "Customer").strip().split(" ", 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else "."

    order_items_payload = [
        {
            "name": item["product_name"],
            "sku": item["sku"],
            "units": int(item["quantity"]),
            "selling_price": float(item["unit_price"]),
            "discount": 0,
            "tax": 0,
        }
        for item in items
    ]

    payload = {
        "order_id": order["order_number"],
        "order_date": str(order["created_at"])[:16],
        "pickup_location": Settings.SHIPROCKET_PICKUP_LOCATION,
        "billing_customer_name": first_name,
        "billing_last_name": last_name,
        "billing_address": order["shipping_address"],
        "billing_address_2": order.get("landmark", ""),
        "billing_city": order["city"],
        "billing_pincode": order["pincode"],
        "billing_state": order["state"],
        "billing_country": "India",
        "billing_email": order.get("customer_email") or "customer@fashionzone04.in",
        "billing_phone": order["customer_phone"][-10:],
        "shipping_is_billing": True,
        "order_items": order_items_payload,
        "payment_method": "COD" if order["payment_method"] == "cod" else "Prepaid",
        "sub_total": float(order["total_amount"]),
        "length": 30,
        "breadth": 25,
        "height": 8,
        "weight": max(0.3, 0.35 * sum(int(i["quantity"]) for i in items)),
    }
    return _http_json(f"{SHIPROCKET_BASE}/orders/create/adhoc", method="POST", payload=payload, token=token)


def track_awb(awb_code: str) -> dict:
    if not Settings.shiprocket_configured():
        raise ShiprocketNotConfiguredError(
            "Shiprocket credentials are not configured in .env."
        )
    token = authenticate()
    return _http_json(f"{SHIPROCKET_BASE}/courier/track/awb/{awb_code}", method="GET", token=token)
