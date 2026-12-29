# Railway demo deployment

Use a single replica on a dedicated project with fresh PostgreSQL and Redis. This setup groups processes in one container, reducing isolation compared with Compose. It does not copy local data. Keep production on the separate-service setup until security, load, backups and provider integration are validated.

1. Keep the GitHub service root at the repository root. Remove custom start and build commands. Set RAILWAY_DOCKERFILE_PATH to railway/Dockerfile, replacing the gateway-only path. Set the health check to /ready and allow 300 seconds for migration and startup.
2. Use Railway variable references to the private database and cache. For services named Postgres and Redis the backend needs these variables (adjust names if different).

```
PGHOST=${{Postgres.PGHOST}}
PGPORT=${{Postgres.PGPORT}}
PGUSER=${{Postgres.PGUSER}}
PGPASSWORD=${{Postgres.PGPASSWORD}}
REDISHOST=${{Redis.REDISHOST}}
REDISPORT=${{Redis.REDISPORT}}
REDISPASSWORD=${{Redis.REDISPASSWORD}}
ORIGIN=https://gym-app-kappa-gilt.vercel.app
DOMAIN=srmap.edu.in
```

3. This assumes a dedicated PostgreSQL admin with permission to create databases and roles. Never connect to a shared or existing production cluster. Use private endpoints only. Do not expose Redis or PostgreSQL publicly.
4. In a private PowerShell terminal at the project root run `python railway/keys.py | Set-Clipboard` once. Save the generated JSON securely in a password manager and paste it as the single backend variable APP_KEYS. Clear the clipboard. Never regenerate it for an existing database. Do not commit secrets.
5. Set GOOGLE_ID, GOOGLE_SECRET and BOOTSTRAP_EMAIL privately on the backend. Use the Vercel origin plus /api/auth/callback in Google OAuth. Clear BOOTSTRAP_EMAIL after confirming the first admin. Leave SMTP_HOST unset for the trial.
6. Deploy only when ready to start consuming credit. Use Railway's injected PORT. Check /ready, then configure Vercel to proxy /api/* to the HTTPS gateway stripping /api. Configure SPA fallback after the API route. The gateway sees proxy IPs, so rate limiting may be shared. Verify auth cookies, sign-in, sign-out, camera and booking before inviting users.
