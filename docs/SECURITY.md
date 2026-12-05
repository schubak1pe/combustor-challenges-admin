# Security and reliability

## Assets

- Administrator credentials and sessions (full campaign control).
- Player tokens and install ids.
- Submissions: screenshots, engine snapshots, metrics, reports.
- The database and the uploaded files.
- The integrity of the weekly schedule (only one official challenge).

## Implemented controls

| Area | Control | Where |
|---|---|---|
| Passwords | `scrypt` (N=2^14, r=8, p=1, 64-byte key), random 16-byte salt, constant-time compare | `backend/app/security.py` |
| Admin sessions | HS256 JWT, `exp`, `iat`, `jti`, `ver`; 12 h default | `security.create_token`, `deps._principal_from_token` |
| Revocation | `token_version` bump on role change, deactivation, password change | `routers/admins.py`, `routers/auth.py` |
| Roles | owner/admin/reviewer/viewer with an explicit permission set | `security.ROLES` |
| Player isolation | player tokens fail every `/admin/*` route with 403 | `deps.require_admin` |
| Brute force | 10 failed logins per IP per minute; success clears the bucket | `routers/auth.py` |
| IDOR | submissions/attempts are always filtered by the authenticated player id | `routers/submissions.py` |
| Duplicate submissions | one open attempt policy + `submissions.attempt_id` unique | `models.Submission`, `routers/submissions.py` |
| Deadline spoofing | server clock only; `now >= ends_at` rejected; no client timestamps trusted | `services/campaign.py`, `routers/submissions.py` |
| Two active challenges | lock row + partial unique index + transaction | `models.Challenge.__table_args__`, `services/campaign.ensure_campaign_state` |
| Upload size | screenshot 8 MiB, payload 2 MiB, image 4 MiB (configurable) | `config.py`, routers |
| Upload type | magic-byte sniffing (PNG/JPEG/WEBP); extension is not trusted | `services/storage.sniff_image` |
| Path traversal | files stored under `STORAGE_DIR`; reads resolve and verify containment | `services/storage.resolve_within` |
| Input validation | Pydantic schemas, rule disjointness, weekly window checks, queue conflicts | `backend/app/schemas.py`, `routers/challenges.py` |
| Audit | every admin mutation and every submission receipt | `services/audit.py` |
| HTTP headers | `nosniff`, `DENY` framing, `no-referrer`, `no-store` on campaign reads | `main.py` middleware |
| Transport | HTTPS terminated by Caddy/nginx; optional redirect via `ENFORCE_HTTPS` | `deployment/` |
| Secrets | admin token memory-only; player token device file; JWT secret from env or a 0600-style file | `config.resolve_secret`, `admin-app/services/api.py` |

## Threat model and residual risks

### 1. Cheating / forged evidence
The screenshot and the engine snapshot are produced by the client. A modified
client can lie. Mitigations are **human review** and consistency checks
(the report, metrics and screenshot must agree). The system is not an anti-cheat;
it is a competition workflow. This is documented in the API and mod docs.

### 2. Player identity
Registration is device-bound (`install_id` generated once). Reinstalling or
deleting the file creates a new identity; a determined player can create several.
There are no email/password player accounts and no Steam OpenID integration.
For a stricter model, add Steam ticket verification or an account system; that is
outside the current scope.

### 3. Catalog poisoning
Any player token may upload a catalog version because the mod must be able to.
Controls: entry counts, 8 MiB cap, content hashing/dedup and diff review. A
malicious catalog cannot change challenge rules by itself, but it can raise a
false "catalog changed" alert. Administrators should treat the catalog as
informational and prefer importing a catalog from a trusted install.

### 4. Uploaded files
Images are only served to authenticated administrators as `FileResponse` with the
sniffed type. There is no image re-encoding, so an image parser vulnerability in
the admin browser/OS remains theoretically possible. The console uses Qt's image
loader, not a browser. Keep the backend and console updated.

### 5. Denial of service
- Login is throttled per IP; submissions are limited by attempts and deadlines.
- There is no global rate limit or WAF. Put the service behind Caddy/Cloudflare
  and keep body limits small.
- Uploads are size-checked before writing, but disk quotas are the operator's
  responsibility.

### 6. Sessions
- Admin tokens are not persisted by the console; closing it ends the session.
- Player tokens are valid 30 days and stored in plaintext on the player's PC.
  They can only read the campaign, upload catalog data and submit; they cannot
  read other players' data or modify challenges.
- Changing an admin password revokes all sessions, including the current one.

### 7. Transport and deployment
- Development uses HTTP on localhost. Production **must** use HTTPS; Caddy
  handles certificates in the supplied compose stack.
- `ENFORCE_HTTPS=true` plus correct `X-Forwarded-Proto` prevents plaintext
  sessions behind the proxy.
- The Windows executable is unsigned; distribute it over a trusted channel and
  consider code signing.
- `INITIAL_ADMIN.txt` contains a generated password; delete it after the first
  login (or set `SEED_ADMIN_PASSWORD`).

### 8. Availability and correctness
- The transition is idempotent and self-healing on the next request.
- SQLite supports one writer; production should use PostgreSQL (compose does).
- No automatic schema migrations yet; plan column changes.
- Backups are documented but not automated by the app.

## Operational checklist

- [ ] `SECRET_KEY` is long, random and not committed.
- [ ] `SEED_ADMIN_PASSWORD` changed after first login.
- [ ] HTTPS active; HTTP redirects.
- [ ] `ALLOW_SQLITE=false` in production if PostgreSQL is used.
- [ ] Daily `pg_dump` + storage archive, tested restore.
- [ ] Backend and console updated together (API is versioned under `/api/v1`).
- [ ] Admin accounts follow least privilege (reviewer for reviewers).
- [ ] Audit log reviewed after each weekly transition.
