# FashionZone 04 — Production Deployment & Operations Guide

## 1. Pre-Deployment Security Checklist
Before putting FashionZone 04 live on the internet:
1. Copy `.env.example` to `.env` and set:
   - `APP_ENV=production`
   - `SESSION_SECRET`: generate a random 64-character hex string:
     ```bash
     python3 -c "import secrets; print(secrets.token_hex(32))"
     ```
   - `ADMIN_EMAIL` & strong unique `ADMIN_PASSWORD`
   - `CORS_ALLOWED_ORIGINS=https://your-domain.in`
2. Restrict `.env` permissions: `chmod 600 .env`
3. Change `HOST=127.0.0.1` and place **Nginx** (or Caddy) with **HTTPS / Let's Encrypt SSL** in front of the app.
4. Run the automated test suite (`python3 -m unittest discover -s Tests -p "test_*.py" -v`) and verify all tests pass.

---

## 2. Hosting on a Linux VPS (Ubuntu 22.04 / 24.04)

### Step A: Upload & Extract
```bash
sudo mkdir -p /var/www/fashionzone04
sudo chown -R $USER:$USER /var/www/fashionzone04
unzip FashionZone04.zip -d /var/www/
cd /var/www/fashionzone04
cp .env.example .env
nano .env
python3 Database/seed.py
```

### Step B: Systemd Service (`/etc/systemd/system/fashionzone04.service`)
```ini
[Unit]
Description=FashionZone 04 E-Commerce Server
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/var/www/fashionzone04
ExecStart=/usr/bin/python3 /var/www/fashionzone04/Backend/server.py
Restart=always
RestartSec=3
EnvironmentFile=/var/www/fashionzone04/.env

[Install]
WantedBy=multi-user.target
```
Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now fashionzone04
sudo systemctl status fashionzone04
```

### Step C: Nginx Reverse Proxy + SSL
```nginx
server {
    listen 80;
    server_name fashionzone04.in www.fashionzone04.in;

    client_max_body_size 8M;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
Enable SSL with Certbot:
```bash
sudo certbot --nginx -d fashionzone04.in -d www.fashionzone04.in
```

---

## 3. Enabling Live Razorpay Payments
1. Sign up / log in to [Razorpay Dashboard](https://dashboard.razorpay.com/).
2. Generate API Keys (**Test Mode** first, then **Live Mode** after KYC approval).
3. Add to `.env`:
   ```env
   RAZORPAY_KEY_ID=rzp_test_xxxxxxxx
   RAZORPAY_KEY_SECRET=your_secret_here
   RAZORPAY_WEBHOOK_SECRET=your_webhook_secret_here
   ```
4. In Razorpay Webhooks, register:
   - **URL:** `https://your-domain.in/api/payments/razorpay/webhook`
   - **Events:** `payment.captured`, `order.paid`, `payment.failed`
5. Restart the service: `sudo systemctl restart fashionzone04`
6. Confirm `/api/health` shows `"razorpay": { "configured": true }`.
7. Complete a ₹1 test transaction end-to-end before announcing live UPI/Cards.

---

## 4. Enabling Live Shiprocket Courier Integration
1. Log in to [Shiprocket](https://app.shiprocket.in/) and create an API User (`Settings → API → Create API User`).
2. Verify your exact pickup location nickname (`Hyderguda` / `Primary`) and PIN code (`500029`).
3. Add to `.env`:
   ```env
   SHIPROCKET_EMAIL=api-user@your-domain.in
   SHIPROCKET_PASSWORD=your_api_user_password
   SHIPROCKET_PICKUP_LOCATION=Primary
   SHIPROCKET_PICKUP_PINCODE=500029
   ```
4. Restart the service and click **Book on Shiprocket** inside any confirmed order in Admin.

---

## 5. Automated Daily Database Backups
Add a cron job (`crontab -e`):
```cron
0 2 * * * /usr/bin/python3 /var/www/fashionzone04/Database/backup.py --keep 30 >> /var/log/fz04-backup.log 2>&1
```
You can also trigger an instant backup anytime from **Admin Panel → Settings & Backup → Create Backup Snapshot Now**.

### Restore From Backup
```bash
sudo systemctl stop fashionzone04
cp /var/www/fashionzone04/Database/backups/fashionzone04_backup_YYYYMMDD_HHMMSS.db /var/www/fashionzone04/Database/fashionzone04.db
sudo systemctl start fashionzone04
```

---

## 6. Windows Local Testing Note
On Windows, open PowerShell/CMD inside `FashionZone04\` and run:
```powershell
copy .env.example .env
py -3 Database\seed.py
py -3 Backend\server.py
```
Then open `http://127.0.0.1:5000/` and `http://127.0.0.1:5000/admin`.
