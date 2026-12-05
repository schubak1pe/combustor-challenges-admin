# API reference (v1)

Base URL: `https://<host>` · prefix: `/api/v1` · OpenAPI: `/openapi.json`, `/docs`.

Authentication: `Authorization: Bearer <jwt>`. Two token kinds exist:

- **admin** (`typ=admin`, 12 h): every `/admin/*` route, permissions by role.
- **player** (`typ=player`, 30 d): campaign reads, catalog upload, submissions.

Errors use FastAPI's shape `{"detail": "..."}` (or a list for validation errors)
with 4xx/5xx codes. `429` is returned after 10 failed admin logins per minute.

## Public / player

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | — | DB probe + server time |
| POST | `/players/register` | — | `{install_id, display_name}` → player token |
| GET | `/players/me` | player | profile |
| GET | `/campaign/current` | optional | active challenge, server time, next start, my attempts, participation |
| GET | `/campaign/history` | — | completed weeks (`limit`, `offset`) |
| GET | `/campaign/{id}` | — | active/completed challenge detail |
| GET | `/campaign/{id}/image` | — | challenge image |
| GET | `/campaign/{id}/submissions/me` | player | my submissions for a challenge |
| POST | `/submissions` | player | multipart `payload` + `screenshot` |
| GET | `/submissions/mine` | player | my last 100 submissions |
| POST | `/catalog` | player/admin | upload exported game catalog |
| GET | `/catalog/latest` | any token | latest catalog summary |
| GET | `/catalog/{id}` | any token | payload |
| GET | `/catalog/versions` | admin `catalog:read` | version list |
| GET | `/catalog/{id}/diff` | admin `catalog:read` | diff vs previous/`from_id` |

### Example: current campaign

```http
GET /api/v1/campaign/current
Authorization: Bearer eyJ...
```

```json
{
  "server_time": "2026-12-05T12:00:00Z",
  "timezone": "America/New_York",
  "active": {
    "id": "4e051549...",
    "title": "Week 12 — Thrust under pressure",
    "difficulty": "hard",
    "status": "active",
    "starts_at": "2026-11-30T05:00:00Z",
    "ends_at": "2026-12-07T05:00:00Z",
    "rules": {
      "allowed_tools": ["Generator", "Valve"],
      "forbidden_tools": ["BlackHole"],
      "allowed_materials": ["Steel"],
      "forbidden_materials": [],
      "allowed_gases": ["Fuel"],
      "forbidden_gases": [],
      "required_components": [{"kind": "Generator", "min_count": 1, "max_count": 4}],
      "limits": {"max_injectors": 4, "max_injector_rate": 120.0}
    },
    "objectives": [{"id": "obj-1", "title": "Reach 300 N", "metric": "Thrust", "target": 300.0}]
  },
  "next_starts_at": "2026-12-07T05:00:00Z",
  "attempts": [],
  "participation": "none"
}
```

The **next challenge title is never sent to players**, only its start instant.

## Admin authentication

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/login` | — | `{username, password}` → admin token |
| GET | `/auth/me` | admin | profile |
| POST | `/auth/password` | admin | change own password (revokes sessions) |

## Admin challenges

| Method | Path | Permission |
|---|---|---|
| GET | `/admin/challenges?state=` | `challenges:read` |
| POST | `/admin/challenges` | `challenges:write` |
| GET | `/admin/challenges/{id}` | `challenges:read` |
| PATCH | `/admin/challenges/{id}` | `challenges:write` |
| POST | `/admin/challenges/{id}/publish` | `challenges:publish` |
| POST | `/admin/challenges/{id}/cancel` | `challenges:publish` |
| DELETE | `/admin/challenges/{id}` | `challenges:write` |
| POST | `/admin/challenges/{id}/reorder?position=N` | `challenges:write` |
| POST | `/admin/challenges/{id}/image` | `challenges:write` |
| GET | `/admin/challenges/{id}/participants` | `challenges:read` |

`starts_on` is a local date; the backend snaps it to the Monday of that week and
computes `[Monday 00:00 NY, next Monday 00:00 NY)`. Two challenges cannot share
the same week. Drafts and cancelled challenges without history can be deleted.

## Admin submissions

| Method | Path | Permission |
|---|---|---|
| GET | `/admin/submissions?state=&challenge_id=&since=&limit=&offset=` | `submissions:read` |
| GET | `/admin/submissions/{id}` | `submissions:read` |
| GET | `/admin/submissions/{id}/screenshot` | `submissions:read` |
| POST | `/admin/submissions/{id}/review` | `submissions:review` |

Review body: `{"decision": "approved"|"rejected", "comment": "..."}`.
Only `pending_review` submissions can be reviewed. Approval closes participation;
rejection reopens it if the week is still active and settings allow it.

## Admin dashboard / settings / audit

| Method | Path | Permission |
|---|---|---|
| GET | `/admin/dashboard` | `dashboard:read` |
| GET | `/admin/audit?limit=&offset=` | `audit:read` |
| GET | `/admin/settings` | `settings:read` |
| PUT | `/admin/settings` | `settings:write` |

Settings: `open_attempts_per_challenge` (1–10),
`allow_new_attempt_after_reject`, `require_screenshot`,
`max_screenshot_bytes`.

## Administrator accounts

| Method | Path | Permission |
|---|---|---|
| GET | `/admin/admins` | `admins:read` |
| POST | `/admin/admins` | `admins:write` (owner) |
| PATCH | `/admin/admins/{id}` | `admins:write` (owner) |
| POST | `/admin/admins/{id}/password` | `admins:write` (owner) |

The last owner cannot be demoted, and an administrator cannot deactivate
themselves.

## Submission multipart

```http
POST /api/v1/submissions
Authorization: Bearer <player>
Content-Type: multipart/form-data

payload = <JSON matching submission_payload.schema.json>
screenshot = engine.png (image/png, ≤ max_screenshot_bytes)
```

The backend stores the whole payload plus extracted fields. `report.violations`
is informational: a warning never auto-rejects; humans decide.

## Notes

- `server_time` is authoritative for activation and deadlines.
- All campaign responses send `Cache-Control: no-store`.
- Timestamps are UTC ISO-8601 with `Z`; `*_at_local` fields are New York time.
- The console and the mod use the same contracts; generated schemas live in
  `shared/schemas/`.
