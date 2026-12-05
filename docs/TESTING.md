# Testing

All commands below were executed while building this project. Dates refer to
December 2026, on Windows 10/11 x64 with Python 3.13.14 and .NET SDK 6.0.428.

## 1. Backend — 32 tests

```powershell
cd backend
python -m pytest
# 32 passed, 4 warnings in ~10 s
```

Coverage:

| File | What it proves |
|---|---|
| `tests/test_time.py` | Monday 00:00 New York; 167 h spring-forward, 168 h normal, 169 h fall-back weeks; any day snaps to the same week |
| `tests/test_campaign.py` | due challenge activates; lowest queue wins; expired active completes; open attempts expire; missed weeks never activate late; the partial index rejects two active rows |
| `tests/test_auth.py` | login success/failure, missing token, player cannot use admin API, reviewer cannot create challenges, role deactivation revokes the token |
| `tests/test_challenges.py` | weekly snapping, publish requires a week, overlapping weeks rejected, reorder, delete rules, active cancel rejected, mutually exclusive rules |
| `tests/test_submissions.py` | full upload → list → detail → screenshot → approve flow; duplicate blocked; rejection allows retry; screenshot required; late submission rejected; player cannot read admin endpoints; configurable attempt limit |
| `tests/test_catalog.py` | first upload, dedup by content hash, changed version + summary, diff, authentication required, invalid body |
| `tests/test_concurrency.py` | four threads racing the weekly transition leave exactly one active challenge |

### PostgreSQL 16.9

The same suite was run against a portable PostgreSQL 16.9 server:

```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:55432/combustor_test"
python -m pytest -p no:warnings
# 32 passed in 24.02s
```

The fixture drops and recreates the schema for every test, so SQLite and
PostgreSQL exercise the same code paths. PostgreSQL found a real bug that SQLite
ignored: `audit_log.target_id` was `VARCHAR(40)` and the catalog hash is 64
characters. It is now `VARCHAR(128)`. Existing databases need:

```sql
ALTER TABLE audit_log ALTER COLUMN target_id TYPE VARCHAR(128);
```

The e2e script was also run against PostgreSQL (`E2E_DATABASE_URL=...`): all
steps passed.

## 2. Admin console — offscreen smoke test

```powershell
cd admin-app
$env:QT_QPA_PLATFORM="windows"   # or "offscreen"
python tests\smoke_ui.py
# UI SMOKE OK · 9 pages
```

It constructs the login window, builds the main window with a fake API, visits
every page (dashboard, creator, queue, active, submissions, history, catalog,
admins, settings), renders the dashboard and exits. A screenshot is written to
`admin-app/tests/smoke-dashboard.png`.

The PyInstaller build was produced and launched:

```powershell
python -m PyInstaller --noconfirm build\combustor-admin.spec
# dist\CombustorAdmin\CombustorAdmin.exe  (~115 MB folder)
# launched offscreen; process stayed alive (no import error)
```

### Live UI test (real backend, real data)

```powershell
cd admin-app
python tests\smoke_live.py
# LIVE UI OK · dashboard, submissions, active, catalog, creator
```

This starts a temporary backend, creates a catalog, a published challenge and a
submission with a real PNG, then drives the actual console: dashboard counters,
submission table + detail + screenshot decode, active challenge, catalog version
list and creator readiness.

## 3. End-to-end over real HTTP

```powershell
python deployment\smoke_e2e.py
```

Starts uvicorn on port 8099 with a throwaway SQLite database (or PostgreSQL when
`E2E_DATABASE_URL` is set) and verifies:

1. owner login;
2. catalog upload (`created: true`);
3. challenge creation for the current NY week;
4. publish → the campaign endpoint reports it as `active` (server transition);
5. player registration;
6. multipart submission with a real PNG;
7. duplicate submission → 409;
8. admin list/detail/screenshot download (bytes match);
9. approval → participation `approved`;
10. approved player cannot submit again → 409;
11. dashboard counters reflect the review.

Result: all PASS, printed `END-TO-END OK`.

## 4. What was **not** executed here

These are the honest gaps; each has a manual check below.

| Item | Why | Manual check |
|---|---|---|
| In-game panel render / input | the Windows session was **disconnected** (`query session` → `Desc`, `GetForegroundWindow()=0`, `LogonUI` running); Unity does not run frames in that state | reconnect the session and run the self-test from the player-mod repository (it aborts cleanly while disconnected) |
| In-game screenshot capture | same | the self-test uploads a real screenshot; the script downloads it to `docs/screenshots/10-ingame-panel.png` |
| Full mod → real backend upload from inside the game | same | the self-test publishes a challenge, builds the rocket demo and runs FINISH; the script queries the API |
| Multi-process activation under PostgreSQL | only threads were exercised on PostgreSQL, not separate uvicorn workers | run 4 workers and two schedulers; the unique index + row lock still yield one active |
| Image upload from the console to a real server | exercised only through the API client in the e2e script | create a challenge with an image in the console |
| Signed installer | out of scope | sign the exe with an Authenticode certificate |

## 5. Reproducing the environment

```powershell
python -m pip install -r backend\requirements.txt
python -m pip install PySide6 requests pyinstaller
dotnet --version   # 6.0.x
```

The backend also needs `tzdata` (installed via requirements) for
`zoneinfo.ZoneInfo("America/New_York")` on Windows.
