# FashionZone 04 – Mens Wear E-Commerce Platform

Complete **single-seller** full-stack e-commerce platform built for **FashionZone 04 – Mens Wear** (Hyderguda, Hyderabad · Pan-India Delivery).

> **Store Details**
> - Brand: **FashionZone 04 – Mens Wear**
> - Phone / WhatsApp: **+91 93476 25946**
> - Instagram: [@fashion._.zone_04](https://www.instagram.com/fashion._.zone_04/)
> - Address: **Hyderguda Pillar No. 143, Near Vignan College, Pochamma Temple, Hyderabad, Telangana**

---

## Project Folder Structure

```plaintext
FashionZone04/
├── Frontend/          # Customer storefront (Home, Runway, Shop, Filters, Flipkart-style PDP, Cart, Wishlist, Checkout, Track Order)
├── Admin/             # Protected 11-module Admin Panel (Dashboard, Products, Categories, Variants, Inventory, Orders, Customers, Coupons, Banners, Reports + CSV, Settings + Backup)
├── Backend/           # Zero-dependency Python 3 threaded REST server, config, security headers & static router
├── Database/          # SQLite relational schema, seed script & online backup utility
├── API/               # Input validation, public storefront APIs & admin-protected CRUD APIs
├── Assets/            # Generated dark-studio menswear photography & runtime admin uploads folder
├── Authentication/    # scrypt password hashing, HMAC-backed DB sessions, login rate limiter
├── Payment/           # Razorpay integration (order creation, HMAC signature & webhook verification, honest unconfigured mode)
├── Shipping/          # Shiprocket integration (auth cache, adhoc order booking, AWB tracking, honest unconfigured mode)
├── Tests/             # Automated end-to-end unittest suite
├── .env.example       # Environment variable template
├── package.json       # Convenience scripts (npm start, test, seed, backup)
├── README.md          # Quickstart & architecture guide
└── Deployment-Guide.md# Production deployment, HTTPS, Razorpay/Shiprocket live setup & backups
```

---

## Quick Start (Local Computer)

### Requirements
- **Python 3.10+** (uses Python standard library + SQLite — **zero mandatory pip packages needed!**)
- Optional: Node.js 18+ if you prefer running `npm start` instead of `python3 Backend/server.py`.

### 1. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` to customize `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SESSION_SECRET`, and (when ready) your live Razorpay & Shiprocket keys.

### 2. Initialize & Seed Database
```bash
python3 Database/seed.py
```
Creates `Database/fashionzone04.db` with:
- 5 Menswear Categories
- 8 Flagship Products & 100+ Size/Colour Variants (`S`, `M`, `L`, `XL`, `XXL`)
- 3 Homepage Banners
- 3 Active Coupons (`FZ10`, `HYD200`, `WELCOME150`)
- 2 Sample Orders for immediate Admin Dashboard preview
- Default Owner Admin account (credentials from `.env`)

### 3. Start the Server
```bash
python3 Backend/server.py
# OR via npm:
npm start
```

Open in your browser:
- **Customer Storefront:** `http://127.0.0.1:5000/`
- **Admin Panel:** `http://127.0.0.1:5000/admin`
- **API Health Check:** `http://127.0.0.1:5000/api/health`

### Default Local Admin Credentials
- **Email:** `admin@fashionzone04.in` (from `.env.example`)
- **Password:** `Admin@FZ04!` (from `.env.example`)

> ⚠️ **Important:** Always change `ADMIN_PASSWORD` and `SESSION_SECRET` before deploying live!

---

## Running Automated Tests
```bash
python3 -m unittest discover -s Tests -p "test_*.py" -v
# OR:
npm test
```

## Creating a Database Backup
```bash
python3 Database/backup.py
```
Snapshots are saved safely (using SQLite online backup API) inside `Database/backups/`.

---

## Honest External Integrations (Razorpay & Shiprocket)
- **Cash on Delivery (COD)** is **fully active** out of the box with real database orders, customer records, coupon discounts, and atomic variant stock deduction.
- **Razorpay** (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`): When credentials are blank, the backend returns HTTP `503 RAZORPAY_NOT_CONFIGURED` and the checkout UI clearly displays `"NEEDS KEYS"`. Live payments are **never faked**.
- **Shiprocket** (`SHIPROCKET_EMAIL`, `SHIPROCKET_PASSWORD`): When credentials are blank, clicking *Book on Shiprocket* in Admin honestly informs you credentials are required; manual courier/AWB/tracking URL entry works immediately.
