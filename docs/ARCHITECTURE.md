# Architecture

## 1. Context and constraints

Combustor is a Unity **6000.3.2f1 IL2CPP** game. We cannot add a "real" plugin API to
it. Everything on the player side is a **MelonLoader** mod compiled against the
interop assemblies generated from that exact build:

```
<GAME>\MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll
<GAME>\MelonLoader\net6\MelonLoader.dll
<GAME>\MelonLoader\net6\0Harmony.dll
```

The game already has a mission/challenge runner. It was audited and deliberately
left unused because it enforces rules by blocking construction. The campaign is a
parallel layer that reads the same simulation (`GasSimulation`, `GasGrid`,
`EngineProbe`) without changing it.

## 2. Components

```
┌─────────────────────┐        HTTPS/JSON        ┌──────────────────────────┐
│  Admin console      │  ─────────────────────►  │  Backend (FastAPI)       │
│  PySide6 / .exe     │  ◄─────────────────────  │  SQLAlchemy + PostgreSQL │
└─────────────────────┘   polling every 10 s     └───────────┬──────────────┘
                                                             │
                                                 screenshots │ JSON
                                                             ▼
┌─────────────────────┐        HTTPS/JSON        ┌──────────────────────────┐
│  Player mod (C#)    │  ─────────────────────►  │  object storage on disk  │
│  MelonLoader        │  campaign / submit       │  backend/var/screenshots │
└─────────────────────┘                          └──────────────────────────┘
         │ reads (never writes rules)
         ▼
   GasSimulation / GasGrid / EngineProbe
```

- **Backend** owns accounts, roles, challenges, the weekly clock, attempts,
  submissions, reviews, the catalog and the audit trail.
- **Admin console** is a thin client. It never owns state; a second admin sees
  changes on the next refresh (10 s) or manual refresh.
- **Mod** is stateless except for the player install id, its player token and its
  in-memory campaign cache.

## 3. Backend layers

```
backend/app/
├── main.py              app factory, middleware, routers, lifespan
├── config.py            env/.env settings, secret resolution
├── database.py          engine/session factory, SQLite pragmas
├── models.py            SQLAlchemy tables
├── schemas.py           Pydantic public contracts
├── security.py          scrypt hashing, JWT, role → permission matrix
├── deps.py              session, optional/required principal, permissions
├── serializers.py       model → API formatting
├── timeutil.py          America/New_York week windows (DST-safe)
├── services/
│   ├── campaign.py      atomic weekly transition, participation state
│   ├── catalog.py       canonical hash + diff
│   ├── storage.py       image sniffing/size limits/path containment
│   ├── settings_service.py  shared attempt rules
│   └── audit.py         audit trail writer
└── routers/
    ├── auth.py, players.py, campaign.py, submissions.py, catalog.py
    └── challenges.py, admin_submissions.py, admins.py, dashboard.py
```

### 3.1 Data model

| Table | Purpose |
|---|---|
| `admins` | username, scrypt hash, role, `token_version` (revocation) |
| `players` | device-bound `install_id`, display name, token version |
| `challenges` | identity, description, week window, queue position, rules JSON, objectives JSON, status |
| `attempts` | one row per player attempt, status `open/submitted/expired/approved/rejected/closed` |
| `submissions` | screenshot path + sha256, full payload, report, metrics, engine, mod/game versions, review |
| `catalog_versions` | canonical content hash, payload, diff summary |
| `settings` | shared runtime rules (`open_attempts_per_challenge`, …) |
| `audit_log` | who did what, to which object |
| `campaign_lock` | single row used to serialise transitions |

`Challenge.rules` is a validated JSON document (`ChallengeRules` in
`backend/app/schemas.py`), not a set of columns, because the rule vocabulary is
still evolving. Everything that must be queried (status, week, queue) is a real
column.

## 4. Weekly clock and atomicity

`timeutil.week_window_utc(date)` computes Monday 00:00 **local New York** and the
next Monday 00:00, then converts both to UTC. Doing the conversion *after*
choosing the local edge is what makes EST/EDT correct: a spring-forward week has
167 hours and a fall-back week 169.

`services.campaign.ensure_campaign_state`:

1. **Fast path** — if an active challenge is still inside its window and nothing
   is due, return without writing.
2. Take the `campaign_lock` row (`UPDATE` = row lock in PostgreSQL, write lock in
   SQLite).
3. Complete finished active challenges, mark missed scheduled weeks as completed.
4. Expire open attempts whose challenge ended.
5. If no active challenge, activate the due scheduled one with the lowest queue
   position.
6. Commit. A concurrent winner triggers `IntegrityError` against the partial
   unique index `ux_challenges_single_active`; the loser rolls back and reloads.

Every campaign read/write endpoint calls this service, so the transition happens
even if the process was down during the boundary.

## 5. Authentication and permissions

Two token types, both HS256 JWTs with `sub`, `typ`, `role`, `ver`, `exp`:

- **admin** — issued by `/auth/login`, memory-only in the console, 12 h default.
- **player** — issued by `/players/register` from the mod's install id, 30 days,
  stored in `UserData/CombustorChallenges/player.json`.

`token_version` is compared on every request. Changing a role, deactivating an
account or changing a password increments it and revokes every existing token.

Roles (`security.ROLES`):

| Role | Capabilities |
|---|---|
| owner | everything, including administrator management |
| admin | challenges, submissions, settings, catalog, audit read |
| reviewer | read + review submissions |
| viewer | read only |

Player tokens can read the current challenge, read the catalog, submit and see
their own submissions. They cannot touch any `/admin/*` endpoint (403).

## 6. Submission pipeline

`POST /api/v1/submissions` (multipart: `payload` JSON + `screenshot` PNG/JPEG/WEBP):

1. Payload size check (2 MiB) and Pydantic validation.
2. Server clock decides: challenge must be `active` and `now < ends_at`.
3. Player must exist; an approved attempt blocks any new attempt.
4. Open attempt is reused, or created subject to
   `open_attempts_per_challenge` and `allow_new_attempt_after_reject`.
5. One submission per attempt (`attempt_id` unique) and other open attempts of
   the same player/challenge are closed — no duplicate submissions.
6. Screenshot is size-checked, magic-sniffed, hashed and written outside the
   database (`STORAGE_DIR/screenshots`); the path is containment-checked on read.
7. Report, metrics, engine snapshot and versions are stored as JSON for the admin
   UI; the audit trail records the receipt.

Review (`POST /admin/submissions/{id}/review`) only works on `pending_review`.
Approving closes participation; rejecting allows a new attempt while the week is
still open (configurable).

## 7. Catalog pipeline

The mod builds a catalog from the live game (`SimDefaults.Walls/Species/Reactions`,
the `Tool` enum and the verified part property schema), adds `Application.version`
and a SHA-256 of `GameAssembly.dll`, and posts it.

The backend:

1. normalises entries and hashes the canonical JSON;
2. if the hash already exists, stores nothing;
3. otherwise inserts a new version and computes added/removed/changed per section
   against the previous version;
4. the admin console shows a "CATALOG CHANGED" banner and lets admins read the
   diff and import a file manually.

## 8. Admin console architecture

```
admin-app/
├── main.py             QApplication + theme + login
├── app/context.py      API + role + catalog cache, Qt signals (navigate/edit/filter)
├── services/api.py     requests wrapper, typed errors, server URL persistence
└── ui/
    ├── theme.py        palette + global QSS
    ├── widgets.py      stats, pills, arc gauge, grid panel
    ├── async_utils.py  QThreadPool tasks (no blocking UI)
    ├── login.py, main_window.py
    └── pages/          dashboard, creator, queue, active, submissions,
                        history, catalog, admins, settings
```

- All network calls run in `QThreadPool`; results return through Qt signals.
- The catalog drives every selector; the creator refuses to save without it.
- The rule matrix is a three-tab table with mutually exclusive ALLOW/FORBID
  checkboxes, a filter and per-week quantities.
- Screenshots are fetched with the admin token and never exposed publicly.

## 9. Mod architecture

```
game-mod/
├── Core/         MelonMod, config, HTTP client, DTOs, player identity
├── Campaign/     polling, server-time offset, payload builder, submission
├── Rules/        pure engine snapshot + RuleEngine (no Unity references)
├── Telemetry/    game → snapshot, catalog exporter, game hash
├── Submission/   screenshot capture + downscale
├── UI/           IMGUI panel, chip, pause-menu entry
└── Tests/        console project that runs the rule engine offline
```

- `Rules/*` is deliberately Unity-free so it can be unit-tested (and reused).
- `Telemetry/SnapshotBuilder` is the only place that touches `Il2CppGasSim`.
- The panel is drawn from a `GasSimHud.OnGUI` postfix, exactly like the existing
  Probe Charts mod, and claims pointer input only over its own rectangles.
- The countdown uses the `server_time` returned by the backend plus a local
  `Stopwatch` delta; the PC clock never decides whether a challenge is open.

## 10. Why not the native mission system

| Native system | This project |
|---|---|
| `MissionRunner` blocks forbidden tools and freezes the design | independent, warning only |
| Missions are binary `.mission` v13, generated by an in-game editor | JSON rules managed by admins |
| One mission runs at a time per session, chosen from a menu | one campaign week, backend authoritative |
| No account/role model | admin accounts, roles, audit |
| Leaderboard per mission via Steam | submissions reviewed by humans |

The native system is still detected and left untouched; the mod never calls
`MissionRunner`.
