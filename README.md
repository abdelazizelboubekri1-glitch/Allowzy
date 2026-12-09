# Allowzy | اللوزي

Bilingual workshop management and customer order tracking. Responsive web application for iPhone, Android and desktop. Initial release; deployment and phone testing are required before use with real customer data.

## Render deployment / النشر

Open Render Dashboard, choose New > Blueprint, connect this repository on main and review render.yaml. It creates a paid Starter web service with a persistent 1 GB disk. Set ADMIN_PASSWORD to a unique, random password of at least 16 characters in Render only. Do not commit it. Keep COOKIE_SECURE=1. Check the total price before approval.

After deployment, open the actual HTTPS URL provided by Render. Customer tracking is at / and administration at /admin. To install on iPhone, open Safari > Share > Add to Home Screen. Android: Chrome > menu > Install app or Add to Home Screen. Internet is required. Icons are generated at Docker build time by make_icons.py.

## Data and security

The service starts with no customer records. The SQLite database is stored on the persistent disk at /var/data/allouzi.sqlite3, including photos and sessions; never commit this file. Verify the mount and test a redeploy with test records before real use. Maintain encrypted, off-service backups and test restores. Share each cryptographically random tracking number only with the relevant customer: anyone with the number can view customer-visible data. Private customer contact details, team, cost and private notes are excluded from the customer view. One administration account; no individual worker accounts, automated WhatsApp messages or inventory yet. BHD is the default currency. User-entered text is displayed as written, not automatically translated. No independent security audit or real-phone verification has been performed.

Local testing only: install requirements, run python make_icons.py, set ADMIN_PASSWORD and COOKIE_SECURE=0 only for localhost, then run python app.py. Use HTTPS and secure cookies for deployment.
