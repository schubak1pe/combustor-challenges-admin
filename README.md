# Combustor Challenges — Administrator Platform

Backend and Windows console for the **weekly Combustor challenge campaign**.

This repository contains **only the administrator side**: the PySide6 desktop
console and the FastAPI/PostgreSQL service it talks to. Players install the
game mod from the separate repository:

**Player mod:** https://github.com/schubak1pe/combustor-challenges-mod

![Dashboard](docs/screenshots/01-dashboard.png)

## What it does

- One active challenge at a time, switching every **Monday 00:00 America/New_York**
  (EST/EDT handled by `tzdata`; atomic activation in the database).
- Admin console: dashboard, challenge creator, queue, active week, submission
  review with screenshot/engine data, history, game catalog and accounts.
- Backend: accounts, roles, attempts, submissions, screenshots, reviews, audit,
  catalog versions, OpenAPI.
- Players submit from the mod; administrators approve or reject.

## Quick start

### Backend

```powershell
cd backend
python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://127.0.0.1:8000/docs. The first run creates an owner account:

- `SEED_ADMIN_PASSWORD` if set;
- otherwise a random password in `backend/var/INITIAL_ADMIN.txt`.

SQLite is the development default. PostgreSQL is supported and tested; see
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and `deployment/`.

### Admin console

```powershell
cd admin-app
python -m pip install PySide6 requests
python main.py
```

Packaged Windows build:

```powershell
python -m PyInstaller --noconfirm build\combustor-admin.spec
# dist\CombustorAdmin\CombustorAdmin.exe
```

### Docker / PostgreSQL / HTTPS

```bash
cd deployment
cp .env.example .env   # edit DOMAIN, POSTGRES_PASSWORD, SECRET_KEY, SEED_ADMIN_*
docker compose up -d --build
```

## Repository layout

```
backend/      FastAPI service, SQLAlchemy models, 32 tests
admin-app/    PySide6 console, PyInstaller spec
shared/       JSON schemas and examples
deployment/   Docker, PostgreSQL, Caddy, e2e smoke test
docs/         architecture, API, deployment, security, testing, screenshots
```

## Tests

- Backend: **32/32 on SQLite and PostgreSQL 16.9**.
- End-to-end HTTP flow on both engines.
- Console: offscreen UI smoke + live UI test against a real backend.
- Windows `.exe` built and launched.

See [docs/TESTING.md](docs/TESTING.md).

## Security

Passwords use scrypt; admin JWTs are revoked via `token_version`; roles are
owner/admin/reviewer/viewer; uploads are size-checked and magic-sniffed; all
administrator actions are audited. Read [docs/SECURITY.md](docs/SECURITY.md)
before exposing the backend publicly.

## Related

- Player mod: https://github.com/schubak1pe/combustor-challenges-mod
- Full screen gallery: [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md)

## License

MIT — see [LICENSE](LICENSE).
