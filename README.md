# Allowzy | اللوزي

Arabic / English workshop-management web app. Free-plan pilot configuration: Render free web service + dedicated Supabase free Postgres project. No Render persistent disk or paid database is provisioned by this blueprint.

1. Create a dedicated Supabase project on the Free plan. Keep the project private. Use a strong database password, stored privately.
2. In Supabase Connect choose Session pooler (port 5432, IPv4-compatible). Copy the PostgreSQL connection URI and replace the password placeholder with the URL-encoded password. Do not send the URI in chat or commit it.
3. In Render create a Blueprint from main. Review the plan: free web service, no disk. In the secret fields set DATABASE_URL to the full pooler URI and ADMIN_PASSWORD to a different unique random password of at least 16 characters. Do not add a payment method if zero spending is required. If account verification or a paid plan is requested, stop and review.
4. Deploy and use the actual HTTPS URL from Render. Use /admin for administration and / for customer tracking. iPhone: Safari > Share > Add to Home Screen. Android: Chrome > menu > Add to Home Screen or Install.
5. Before real customer use, test login, creating a fake order, tracking, both languages, photos, and persistence after redeploy; verify that private fields remain private. Keep encrypted off-service backups.

Free-tier limitations: Render sleeps after inactivity and enforces monthly limits; Supabase can pause inactive projects and has database/storage/egress quotas. Images are compressed and stored in Postgres, consuming the database quota. No uptime guarantee. The Postgres migration is not yet integration-tested on a live service. The app starts with no customer data and uses a dedicated non-public database schema; only the administrator sets secrets. Anyone holding an order's random tracking number can see customer-visible details. No worker accounts yet. Currency defaults to BHD. User-entered text is not auto-translated.
