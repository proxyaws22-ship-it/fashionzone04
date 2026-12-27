"""Razorpay Payment Gateway integration for FashionZone 04.

HONEST INTEGRATION GUARANTEE:
- If RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are not configured in `.env`, this module
  NEVER fakes a live payment or order. It explicitly raises RazorpayNotConfiguredError.
- When real credentials are provided, it creates orders via Razorpay REST API,
  verifies checkout signatures using HMAC-SHA256, and verifies webhook signatures.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import urllib.error
import urllib.request

from Backend.config import Settings


class RazorpayNotConfiguredError(RuntimeError):
    pass


class RazorpayAPIError(RuntimeError):
    pass


def get_status() -> dict:
    return {
        "configured": Settings.razorpay_configured(),
        "webhook_configured": Settings.razorpay_webhook_configured(),
        "mode": "test" if Settings.RAZORPAY_KEY_ID.startswith("rzp_test_") else (
            "live" if Settings.razorpay_configured() else "not_configured"
        ),
        "message": (
            "Razorpay is configured."
            if Settings.razorpay_configured()
            else "Razorpay API credentials are not configured in .env. Cash on Delivery is active."
        ),
    }


def create_order(amount_inr: float, receipt: str, notes: dict | None = None) -> dict:
    if not Settings.razorpay_configured():
        raise RazorpayNotConfiguredError(
            "Razorpay credentials (RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET) are not configured. "
            "Configure them in .env before accepting online payments."
        )

    amount_paise = int(round(float(amount_inr) * 100))
    if amount_paise < 100:
        raise ValueError("Minimum Razorpay order amount is ₹1.00 (100 paise).")

    payload = {
        "amount": amount_paise,
        "currency": "INR",
        "receipt": str(receipt)[:40],
        "payment_capture": 1,
        "notes": notes or {},
    }
    raw_auth = f"{Settings.RAZORPAY_KEY_ID}:{Settings.RAZORPAY_KEY_SECRET}".encode("utf-8")
    auth_header = "Basic " + base64.b64encode(raw_auth).decode("ascii")

    req = urllib.request.Request(
        url="https://api.razorpay.com/v1/orders",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
            "User-Agent": "FashionZone04-Ecommerce/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RazorpayAPIError(f"Razorpay API rejected order creation (HTTP {exc.code}): {body[:300]}") from exc
    except Exception as exc:
        raise RazorpayAPIError(f"Failed to connect to Razorpay API: {exc}") from exc


def verify_payment_signature(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    secret_override: str | None = None,
) -> bool:
    secret = secret_override if secret_override is not None else Settings.RAZORPAY_KEY_SECRET
    if not secret:
        raise RazorpayNotConfiguredError("RAZORPAY_KEY_SECRET is not configured.")
    if not (razorpay_order_id and razorpay_payment_id and razorpay_signature):
        return False
    message = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature.strip())


def verify_webhook_signature(raw_body: bytes, received_signature: str, secret_override: str | None = None) -> bool:
    secret = secret_override if secret_override is not None else Settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        raise RazorpayNotConfiguredError("RAZORPAY_WEBHOOK_SECRET is not configured.")
    if not received_signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_signature.strip())
