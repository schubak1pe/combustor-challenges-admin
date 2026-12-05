# Administrator console

Windows desktop client (Python 3.11+ / PySide6) for the campaign backend.

## Run from source

```powershell
cd admin-app
python -m pip install PySide6 requests
python main.py
```

## Build the `.exe`

```powershell
cd admin-app
python -m pip install pyinstaller
python -m PyInstaller --noconfirm build\combustor-admin.spec
```

Result: `dist\CombustorAdmin\CombustorAdmin.exe` plus `_internal\`.
The build is **unsigned**, so Windows SmartScreen may warn on first launch.
Zip the whole `dist\CombustorAdmin` folder for distribution; the executable
cannot run without `_internal`.

## First login

- Backend URL: `https://your-host` (the value is remembered in
  `%APPDATA%\CombustorChallenges\admin.json`).
- Credentials: the owner account created by the backend on first start.
- The token lives only in memory: closing the console requires signing in again.

## Workflow

1. **GAME CATALOG** — import `catalog.json` or launch the game with the mod once.
   The console refuses to build challenges without a catalog, because every list
   must come from the real game.
2. **CHALLENGE CREATOR** — title, difficulty, week (snapped to Monday), brief,
   instructions, allow/forbid matrix, required quantities, numeric limits and
   objectives. Save as draft or schedule immediately.
3. **CHALLENGE QUEUE** — publish, cancel, delete drafts, reorder future weeks.
   Only one week can be published per window.
4. **ACTIVE CHALLENGE** — live week, participants and counts.
5. **SUBMISSIONS** — filter by status/challenge, inspect screenshot, metrics,
   engine counts and the rule report, then approve or reject with a comment.
6. **ADMINS** — owner-only: create accounts, change roles, deactivate, reset
   passwords (revokes sessions).
7. **SETTINGS** — shared attempt rules and your own password.
8. **HISTORY** — completed weeks and their submissions (read-only).

The application polls every 10 seconds while open, so work done by another
administrator appears shortly; `REFRESH` forces it immediately.

## Roles

| Role | Can |
|---|---|
| owner | everything + administrator management |
| admin | challenges, submissions, settings, catalog, audit |
| reviewer | read + review submissions |
| viewer | read only |

The UI hides/disables what the role cannot do; the backend enforces it too.

## Review decisions

- A submission is `PENDING_REVIEW` until a human decides.
- `APPROVED` closes the player's participation in that week.
- `REJECTED` lets the player try again while the week is still open (if the
  backend setting allows it).
- A decision is final in the UI; a second review returns `409`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `cannot reach http://…` | backend not running / wrong URL / firewall |
| `invalid credentials` | password or username; wait a minute if rate-limited |
| `NO CATALOG` | upload the catalog from the game or the **Import** button |
| `that week is already used` | another scheduled/active challenge owns that Monday |
| screenshot panel empty | the submission has no image or the token lost permission |
| `.exe` closes instantly | run from a terminal (`CombustorAdmin.exe`) to see the traceback; `_internal` must sit next to it |
