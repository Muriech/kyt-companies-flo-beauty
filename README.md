# FLO BEAUTY WHOLESALE & RETAIL — Website and Business System

This one system gives you the customer website **and** the admin dashboard (orders, stock, staff, payments, reports).
You do not need to write code. Follow the steps in order.

---------------------------------------------------------------------------------------------------

## PART 1 — Put it online (do this once; ask a friend or freelancer to do it with you if you like, it takes about 1 hour)

### What you need to buy / have
1. **A server (VPS)** running Ubuntu 22.04 or 24.04, with at least 2 GB RAM (about USD 6–12 per month: DigitalOcean, Hetzner, Contabo).
2. **A domain name** (e.g. flobeauty.co.ke) pointing to the server's IP address (an "A record" in the domain settings).
3. **An email account that can send mail** (SMTP). Staff login codes are sent by email, so this is REQUIRED. Gmail with an "app password", Zoho Mail, or a paid service such as Brevo/Mailgun all work.

### Steps (type these on the server; copy and paste each line)
```bash
# 1. Install Docker, Nginx and the HTTPS tool
sudo apt update && sudo apt install -y docker.io docker-compose-v2 nginx certbot python3-certbot-nginx unzip

# 2. Upload flo_beauty.zip to the server (WinSCP / FileZilla / scp), then:
sudo mkdir -p /opt/flo_beauty && sudo chown $USER /opt/flo_beauty
unzip flo_beauty.zip -d /opt && cd /opt/flo_beauty

# 3. Create your settings file
cp .env.example .env
nano .env          # fill in SECRET_KEY, ALLOWED_HOSTS, domain, POSTGRES_PASSWORD and the EMAIL lines (see comments inside)
                   # Save with Ctrl+O, Enter, then exit with Ctrl+X

# 4. Start everything (the first time takes a few minutes)
sudo docker compose up -d --build

# 5. Create YOUR Super Admin account (it asks for your email and a password)
sudo docker compose exec web python manage.py createsuperadmin

# 6. Connect the domain with HTTPS
sudo cp deploy/nginx-flo.conf /etc/nginx/sites-available/flo
sudo nano /etc/nginx/sites-available/flo      # replace yourdomain.co.ke with your real domain
sudo ln -s /etc/nginx/sites-available/flo /etc/nginx/sites-enabled/flo && sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d yourdomain.co.ke -d www.yourdomain.co.ke
```
Open `https://yourdomain.co.ke` — your shop is live. Your staff/admin login is at `https://yourdomain.co.ke/staff/login/`.

### Automatic daily backups (important!)
```bash
sudo crontab -e
# add this line at the bottom (runs every night at 2am):
0 2 * * * cd /opt/flo_beauty && sh deploy/backup.sh >> /var/log/flo_backup.log 2>&1
```
Backups are saved in `/opt/flo_beauty/backups/` (14 days kept). **Also copy them off the server regularly** (download them, or sync to another storage) — a backup on the same server does not protect you if the server is lost.
To restore: `sh deploy/restore.sh backups/<file>.sql.gz`. Test a restore once before you rely on it.

---------------------------------------------------------------------------------------------------

## PART 2 — Setting up your business (in the dashboard, no code)

Sign in at `/staff/login/` with your email + password. A 6-digit code is emailed to you each time.

| Do this first | Where |
|---|---|
| Business name, phone, WhatsApp, social links, opening hours, VAT %, "allow pay at shop" | **Business settings** |
| Add categories and brands | **Categories**, **Brands** |
| Add products (price, wholesale price, wholesale minimum, cost price, photo, opening stock) | **Products → Add product** |
| Sizes/shades: open a product → **Add option** (each option has its own stock) | **Products** |
| Delivery price table for places outside Nairobi (by road km) | **Delivery rates** |
| Create staff and give them a role | **Staff → Add staff member** |
| Edit About, FAQ, Delivery/Returns/Privacy/Terms pages (**the policy pages are drafts you must rewrite**) | **Website pages** |

### Staff and roles
* **Staff → Add staff member**: enter name + email, pick a role. The system shows a temporary password **once**; give it to them. They must choose their own password at first login.
* Built-in roles: Admin (nothing until you tick things), Sales Staff, Stock Manager, Packing Staff, Dispatch Staff.
* **Roles & permissions**: make new roles or change what a role allows — takes effect immediately.
* On a person's page you can tick **extra permissions** just for them. An Admin only sees and can do what you tick. Settings, audit log and role management stay with you (Super Admin) only.
* Suspend a person at any time from their page.

### How an order moves (staff do this on the order page)
New → (payment confirmed automatically by M-Pesa) → Confirmed → **Assign** to a staff member → Picking → Verify picking → Packaging → Packed → Final verification → Ready for dispatch → Dispatched → In transit → Delivered → Completed.
Shop-collection orders skip dispatch. Customers see each step with its time on their tracking page.
Customer paid at the shop? On the order page use **Record payment** (needs the receipt code).
Refunds: record them on the order page **after** you send the money back (the system keeps your books right; it does not send money itself).

---------------------------------------------------------------------------------------------------

## PART 3 — Connect M-Pesa, Google Maps and AI (until you do, those features show a clear "not set up" message — nothing is faked)

### M-Pesa (customers pay by STK push)
1. Register at **developer.safaricom.co.ke**, create an app, test in `sandbox`, then apply for **Go-Live** with your Paybill/Till.
2. Put the values in `.env`: `MPESA_ENVIRONMENT` (`sandbox` or `production`), `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`.
3. Invent a long random word and use it in BOTH `MPESA_CALLBACK_SECRET` and the end of `MPESA_CALLBACK_URL`
   (`https://yourdomain.co.ke/payments/mpesa/callback/THAT-WORD/`).
4. If you use a **Till** (Buy Goods) set `MPESA_TRANSACTION_TYPE=CustomerBuyGoodsOnline`.
5. Apply the change: `sudo docker compose up -d`.
6. **Test with a small real/sandbox payment before announcing.** Check **Business settings → Connections** shows M-Pesa "Connected".

Safety built in: a payment is only accepted after Safaricom itself confirms it; repeated callbacks cannot double-credit; orders unpaid after 30 minutes are cancelled and the stock returns automatically; lost callbacks are recovered every 5 minutes.

### Google Maps (delivery outside Nairobi)
In Google Cloud Console enable **Routes API** (and **Maps JavaScript + Places** for the checkout map). Create two keys: a server key → `GOOGLE_MAPS_API_KEY` (restrict to Routes API), a website key → `GOOGLE_MAPS_BROWSER_KEY` (restrict to your domain). Then add your rows in **Delivery rates**. Without the key or a matching rate, a customer outside Nairobi is told the price is unavailable and can choose collection — the system never guesses a fee.

### AI assistant
Put your key in `AI_API_KEY`. The customer chat ("Ask FLO") and the admin AI only use real figures from your database and respect each person's permissions.

---------------------------------------------------------------------------------------------------

## NEW in this version (version 2)

| Feature | What customers see | What you do in the dashboard |
|---|---|---|
| **Brand ambassadors** (stylists/influencers earn commission) | Page `/ambassador/` explains the programme; customers apply; each approved ambassador gets a personal link `/a/their-name/` and their own earnings page | **Ambassadors**: approve, set each person's commission % (default is in Business settings), see every order they brought, and **record payouts** after you send the money. Commission is earned only after the order is delivered and paid; cancelled/refunded orders cancel it automatically. No commission on someone's own purchases. |
| **Wishlist** | Heart button on products; list under My account | nothing to do |
| **Several photos per product** | Gallery under the main photo | Product page → **Extra photos** |
| **Brand pages** | `/brands/` and a page per brand with logo and description | **Brands** (add logo and description) |
| **Timed sales + Sale page** | `/shop/sale/` with a countdown; the discount switches off by itself | On a product set the discount % and **Sale ends at** |
| **Homepage banners** | Slideshow on the home page | **Homepage banners** (choose dates, order, link) |
| **Beauty tips blog** | `/blog/` | **Blog** (write, tick Published) |
| **Newsletter signup** | Box in the page footer, with unsubscribe link | **Newsletter**: see subscribers, download CSV for Mailchimp/Brevo. The system does not send the newsletter itself. |
| **"Notify me when back in stock"** | On out-of-stock products | automatic email when you add stock |
| **Recently viewed** | Row on the home and product pages | nothing to do |

New permissions you can give staff: *Approve and manage brand ambassadors*, *Record ambassador payouts* (Roles & permissions). Banners and blog use the existing *Edit website pages* permission; newsletter uses *Manage coupons and promotions*.

**Upgrading an already-running site:** replace the files, then `sudo docker compose up -d --build`. The database upgrades itself and keeps all existing data.

---------------------------------------------------------------------------------------------------

## Daily life and maintenance
* Update the code later: replace the files, then `sudo docker compose up -d --build` (the database updates itself safely).
* See problems: `sudo docker compose logs -f web`
* Low-stock alerts go to the email in **Business settings** and appear in staff notifications.
* Run the self-tests (for a developer): `docker compose exec web python manage.py test tests`

## Honest limits you should know
* Speed: pages answered in ~0.01–0.15 s in my test, and 50 simultaneous visitors finished under half a second on a small machine. Real-world speed depends on your server and visitors' internet. I make no claim about thousands of simultaneous users without load testing on your actual server.
* Customer "email verification" at signup is not included (accounts are active immediately). Password reset by email works.
* Receipts open as a printable page (use Print → Save as PDF).
* Product has one photo each. Refund payouts are recorded, not sent automatically.
* The Privacy/Terms/Returns pages are placeholders; have them reviewed before launch.
* Staff and customers share one login cookie domain but have completely separate login pages, rules and timeouts.
