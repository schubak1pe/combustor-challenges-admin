# Deployment

The backend is a normal ASGI app. This document covers local, VPS and Docker
setups, plus the two client deliverables.

---

## A. Local / LAN (SQLite, fastest)

```powershell
cd backend
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- Database: `backend/var/combustor.db` (WAL mode).
- Images: `backend/var/screenshots`, `backend/var/images`.
- First-run credentials: `SEED_ADMIN_PASSWORD` or `var/INITIAL_ADMIN.txt`.
- For players on the LAN, set the mod `BackendUrl` to
  `http://<server-ip>:8000` and allow the port in Windows Firewall.

SQLite is fine for a small campaign but **must run with a single worker**.

---

## B. Production (PostgreSQL + HTTPS)

### B.1 Docker Compose (recommended)

Requirements: Docker Desktop/Engine with Compose, a domain whose DNS points to
the host, ports 80/443 open.

```bash
cd deployment
cp .env.example .env
# edit .env: DOMAIN, POSTGRES_PASSWORD, SECRET_KEY, SEED_ADMIN_* 
python -c "import secrets;print(secrets.token_urlsafe(48))"   # SECRET_KEY
docker compose up -d --build
docker compose logs -f api
```

Caddy obtains and renews the TLS certificate automatically. The API is then at
`https://<DOMAIN>/api/v1`, docs at `https://<DOMAIN>/docs`.

- `ENFORCE_HTTPS=true` makes the app redirect plain HTTP (behind the proxy).
- `SEED_ADMIN_PASSWORD` is only used when the database has no administrator;
  remove it from `.env` after the first start if you prefer.
- `api_data` holds screenshots and challenge images; `db_data` holds PostgreSQL.
- The API container is not published directly; only Caddy is exposed.

### B.2 Without Docker

1. Install PostgreSQL 15+ and create a database/user.
2. Set:
   ```
   DATABASE_URL=postgresql+psycopg://combustor:password@127.0.0.1:5432/combustor
   SECRET_KEY=<48+ random chars>
   STORAGE_DIR=/srv/combustor/data
   SEED_ADMIN_USERNAME=owner
   SEED_ADMIN_PASSWORD=<initial password>
   ```
3. `pip install -r backend/requirements.txt`
4. Run behind a TLS proxy:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips='*' --workers 4
   ```
   With PostgreSQL you can use multiple workers; the activation lock and the
   partial unique index keep the invariant across processes.
5. Put Caddy/nginx in front and terminate TLS there. Example Caddyfile:

   ```
   challenges.example.com {
       reverse_proxy 127.0.0.1:8000
   }
   ```

### B.3 Health and supervision

`GET /api/v1/health` returns `{ok, server_time, version}`. Point your uptime
monitor at it. `docker compose ps` shows the healthcheck state.

### B.4 Backups

```bash
# Database
docker compose exec -T db pg_dump -U combustor combustor > combustor-$(date +%F).sql

# Uploaded screenshots/images
docker run --rm -v combustorchallenges_api_data:/data -v "$PWD":/backup \
  alpine tar czf /backup/api-data-$(date +%F).tar.gz -C /data .
```

Restore: `psql -U combustor combustor < dump.sql` and untar into the volume.
Schedule both jobs daily; keep at least 14 days.

### B.5 Updates

```bash
git pull
docker compose up -d --build
```

The app runs `Base.metadata.create_all` at startup: new **tables** are created,
but changes to existing columns are **not** migrated automatically (no Alembic
yet). For schema changes, add a migration step or recreate the database before
the first production week. This is a documented limitation.

One migration is already known: `audit_log.target_id` grew from `VARCHAR(40)` to
`VARCHAR(128)` because catalog hashes are 64 characters (PostgreSQL enforced the
limit; SQLite did not):

```sql
ALTER TABLE audit_log ALTER COLUMN target_id TYPE VARCHAR(128);
```

---

## C. Administrator console distribution

1. Build on Windows:
   ```powershell
   cd admin-app
   python -m pip install PySide6 requests pyinstaller
   python -m PyInstaller --noconfirm build\combustor-admin.spec
   ```
2. Zip `dist\CombustorAdmin\` (the `.exe` needs `_internal`).
3. Distribute the zip to administrators only. The executable is unsigned:
   Windows SmartScreen will show a warning until the publisher signs it.
4. Each admin enters the backend URL and their own credentials. Tokens are
   memory-only.

---

## D. Player mod distribution

1. Build:
   ```powershell
   cd game-mod
   dotnet build -c Release -p:GameDir="<game folder>"
   ```
2. Ship `dist\CombustorChallenges.dll` plus `INSTALL.txt`/`README`.
3. Or use `game-mod/build/package.ps1` to produce a versioned zip.
4. Players must set `BackendUrl` in `UserData\MelonPreferences.cfg` the first
   time. You can pre-seed the file in your installer.

---

## E. Environment variables (backend)

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | SQLite `backend/var/combustor.db` | SQLAlchemy URL |
| `SECRET_KEY` | generated file `var/jwt_secret.key` | JWT signing key |
| `ADMIN_TOKEN_MINUTES` | 720 | admin token lifetime |
| `PLAYER_TOKEN_DAYS` | 30 | player token lifetime |
| `STORAGE_DIR` | `backend/var` | screenshots/images/secret |
| `SEED_ADMIN_*` | owner / random | first-run owner |
| `ENFORCE_HTTPS` | false | redirect non-HTTPS |
| `CORS_ORIGINS` | empty | comma-separated browser origins |
| `MAX_SCREENSHOT_BYTES` | 8388608 | upload cap |
| `MAX_PAYLOAD_BYTES` | 2097152 | JSON cap |
| `MAX_IMAGE_BYTES` | 4194304 | challenge image cap |
| `ALLOW_SQLITE` | true | set false in production |
