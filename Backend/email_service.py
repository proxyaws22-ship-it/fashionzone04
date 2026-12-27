"""Zero-dependency SMTP email service for FashionZone 04 shipping tracking notifications."""
from __future__ import annotations

import html
import os
import smtplib
import ssl
from email.message import EmailMessage


def resolve_smtp_config(settings: dict[str, str] | None = None) -> dict:
    s = settings or {}
    host = (s.get("smtp_host") or os.environ.get("SMTP_HOST") or "smtp.gmail.com").strip()
    port_raw = (s.get("smtp_port") or os.environ.get("SMTP_PORT") or "587").strip()
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    user = (s.get("smtp_user") or os.environ.get("SMTP_USER") or "").strip()
    password = (s.get("smtp_password") or os.environ.get("SMTP_PASSWORD") or "").strip()
    from_name = (s.get("smtp_from_name") or os.environ.get("SMTP_FROM_NAME") or s.get("store_name") or "FashionZone 04").strip()
    from_email = (s.get("smtp_from_email") or os.environ.get("SMTP_FROM_EMAIL") or user).strip()
    auto_raw = str(s.get("smtp_auto_email", "true")).strip().lower()
    auto_enabled = auto_raw not in ("0", "false", "no", "off")
    configured = bool(host and port and user and password and from_email)
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "from_name": from_name,
        "from_email": from_email,
        "auto_enabled": auto_enabled,
        "configured": configured,
    }


def _send_email_raw(cfg: dict, to_email: str, subject: str, html_body: str, text_body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{cfg['from_name']} <{cfg['from_email']}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    if int(cfg["port"]) == 465:
        with smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=15, context=context) as server:
            server.login(cfg["user"], cfg["password"])
            server.send_message(msg)
    else:
        with smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=15) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(cfg["user"], cfg["password"])
            server.send_message(msg)


def send_shipping_email(order: dict, settings: dict[str, str] | None = None) -> dict:
    """Send shipping confirmation + tracking link to customer from Admin's configured email."""
    to_email = str(order.get("customer_email") or "").strip()
    if not to_email:
        return {
            "sent": False,
            "configured": resolve_smtp_config(settings)["configured"],
            "message": "Customer did not provide an email address on this order.",
        }

    cfg = resolve_smtp_config(settings)
    if not cfg["configured"]:
        return {
            "sent": False,
            "configured": False,
            "message": (
                "Email not sent because SMTP email settings are not configured yet. "
                "Add your Gmail/SMTP email & App Password in Admin → Settings → Shipping Email."
            ),
        }

    order_no = str(order.get("order_number") or "")
    cust_name = str(order.get("customer_name") or "Customer")
    courier = str(order.get("courier_name") or "Courier Partner").strip() or "Courier Partner"
    awb = str(order.get("awb_code") or "").strip()
    tracking_url = str(order.get("tracking_url") or "").strip()
    store_name = str((settings or {}).get("store_name") or "FashionZone 04")
    phone = str((settings or {}).get("phone") or "+91 93476 25946")

    items = order.get("items") or []
    item_rows_html = "".join(
        f"""
        <tr>
          <td style="padding:10px 8px;border-bottom:1px solid #263042;color:#f3f0eb;font-size:14px;">
            <strong>{html.escape(str(it.get('product_name', 'Item')))}</strong><br/>
            <span style="color:#9ca8b8;font-size:12px;">
              {html.escape(str(it.get('color_name', '')))} / {html.escape(str(it.get('size', '')))} &times; {int(it.get('quantity', 1))}
            </span>
          </td>
          <td style="padding:10px 8px;border-bottom:1px solid #263042;color:#f3f0eb;font-size:14px;text-align:right;white-space:nowrap;">
            &#8377;{int(round(float(it.get('line_total', 0)))):,}
          </td>
        </tr>
        """
        for it in items
    )

    track_btn_html = (
        f"""
        <p style="margin:24px 0;">
          <a href="{html.escape(tracking_url)}" target="_blank" rel="noopener"
             style="display:inline-block;background:#4f7fae;color:#ffffff;text-decoration:none;font-weight:700;padding:12px 24px;border-radius:6px;font-size:14px;">
            Track Your Order &rarr;
          </a>
        </p>
        <p style="color:#9ca8b8;font-size:12px;word-break:break-all;">
          Direct tracking link: <a href="{html.escape(tracking_url)}" style="color:#7fb0e0;">{html.escape(tracking_url)}</a>
        </p>
        """
        if tracking_url
        else f"""<p style="margin:18px 0;color:#cbd5e1;font-size:14px;">Use AWB / Tracking ID <strong>{html.escape(awb or order_no)}</strong> on the {html.escape(courier)} website to track your parcel.</p>"""
    )

    html_body = f"""
    <!doctype html>
    <html><body style="margin:0;padding:24px;background:#0b1120;font-family:Arial,Helvetica,sans-serif;color:#f3f0eb;">
      <div style="max-width:580px;margin:0 auto;background:#121a2b;border:1px solid #263042;border-radius:10px;padding:28px;">
        <div style="font-size:12px;letter-spacing:0.14em;text-transform:uppercase;color:#7fb0e0;font-weight:700;">{html.escape(store_name)}</div>
        <h2 style="margin:8px 0 12px;font-size:22px;color:#ffffff;">Your order has been shipped!</h2>
        <p style="color:#cbd5e1;font-size:14px;line-height:1.5;">
          Hi <strong>{html.escape(cust_name)}</strong>, your order <strong>{html.escape(order_no)}</strong> is on its way from our Hyderabad store.
        </p>
        <div style="background:#0f172a;border:1px solid #263042;border-radius:8px;padding:14px 16px;margin:18px 0;font-size:13.5px;color:#e2e8f0;">
          <div><strong>Courier:</strong> {html.escape(courier)}</div>
          {f'<div style="margin-top:6px;"><strong>AWB / Tracking No.:</strong> {html.escape(awb)}</div>' if awb else ''}
          <div style="margin-top:6px;"><strong>Order Total:</strong> &#8377;{int(round(float(order.get('total_amount', 0)))):,}</div>
        </div>
        {track_btn_html}
        <table style="width:100%;border-collapse:collapse;margin-top:16px;">
          <thead>
            <tr>
              <th style="text-align:left;padding:6px 8px;color:#9ca8b8;font-size:11px;text-transform:uppercase;border-bottom:1px solid #263042;">Item</th>
              <th style="text-align:right;padding:6px 8px;color:#9ca8b8;font-size:11px;text-transform:uppercase;border-bottom:1px solid #263042;">Amount</th>
            </tr>
          </thead>
          <tbody>{item_rows_html}</tbody>
        </table>
        <p style="margin-top:24px;padding-top:16px;border-top:1px solid #263042;color:#94a3b8;font-size:12px;">
          Need help? Call / WhatsApp {html.escape(phone)} &middot; {html.escape(store_name)}
        </p>
      </div>
    </body></html>
    """

    text_lines = [
        f"{store_name} - Your order {order_no} has been shipped!",
        f"Hi {cust_name},",
        f"Courier: {courier}",
    ]
    if awb:
        text_lines.append(f"AWB / Tracking No.: {awb}")
    if tracking_url:
        text_lines.append(f"Track your order here: {tracking_url}")
    text_lines.append("")
    text_lines.append("Items:")
    for it in items:
        text_lines.append(f"- {it.get('product_name')} ({it.get('color_name')}/{it.get('size')}) x {it.get('quantity')}")
    text_lines.append(f"\nSupport: {phone}")

    subject = f"Order Shipped: {order_no} | {store_name}"
    try:
        _send_email_raw(cfg, to_email, subject, html_body, "\n".join(text_lines))
        return {
            "sent": True,
            "configured": True,
            "to": to_email,
            "from": cfg["from_email"],
            "message": f"Tracking email sent to {to_email} from {cfg['from_email']}.",
        }
    except Exception as exc:
        return {
            "sent": False,
            "configured": True,
            "to": to_email,
            "message": f"SMTP error while sending email: {exc}",
        }


def send_test_email(to_email: str, settings: dict[str, str] | None = None) -> dict:
    cfg = resolve_smtp_config(settings)
    if not cfg["configured"]:
        return {
            "sent": False,
            "configured": False,
            "message": "Please fill in SMTP Host, Port, Sender Email, and App Password first.",
        }
    store_name = str((settings or {}).get("store_name") or "FashionZone 04")
    subject = f"Test Email – {store_name} Shipping Alerts"
    html_body = f"""
    <div style="font-family:Arial,sans-serif;padding:20px;background:#0b1120;color:#f3f0eb;border-radius:8px;">
      <h2 style="color:#7fb0e0;margin-top:0;">{html.escape(store_name)} SMTP Connected!</h2>
      <p>Your shipping tracking emails are configured correctly and will be sent from <strong>{html.escape(cfg['from_email'])}</strong> whenever you mark an order as <strong>Shipped</strong>.</p>
    </div>
    """
    text_body = f"{store_name} SMTP Connected! Shipping emails will be sent from {cfg['from_email']}."
    try:
        _send_email_raw(cfg, to_email, subject, html_body, text_body)
        return {
            "sent": True,
            "configured": True,
            "message": f"Test email sent successfully to {to_email} from {cfg['from_email']}!",
        }
    except Exception as exc:
        return {
            "sent": False,
            "configured": True,
            "message": f"Failed to send test email: {exc}",
        }
