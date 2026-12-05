# Screenshot gallery

Captured from the running PySide6 console against a temporary backend seeded with
realistic data (`tests/capture_screens.py`): one active week, one scheduled week,
a draft, a cancelled draft, a completed week, three players, pending/approved/
rejected submissions, two administrator accounts and two catalog versions.

| # | Screen | What it shows |
|---|---|---|
| 00 | **Sign in** | Backend URL, credentials, server test, "remember server". |
| 01 | **Dashboard** | Live week, countdown gauge, next week, player/pending/approved/rejected counters, latest submissions, audit feed. |
| 02 | **Challenge creator** | Draft editor: identity, weekly window, limits, allow/forbid matrix, required quantities, objectives, image and publish buttons. |
| 03 | **Challenge queue** | Future weeks with positions, statuses and edit/publish/cancel/delete/reorder actions. |
| 04 | **Active challenge** | Full rules, objectives, time-left gauge, participants and stats. |
| 05 | **Submissions** | Filterable list; detail with screenshot, rule report, metrics and approve/reject actions. |
| 06 | **History** | Completed weeks and their archived submissions. |
| 07 | **Game catalog** | Latest version, change banner, version list and added/removed/changed diff. |
| 08 | **Administrators** | Accounts, roles, activation and password actions. |
| 09 | **Settings** | Shared attempt rules, screenshot limit, password change, session info. |

## Gallery

![Sign in](screenshots/00-login.png)

![Dashboard](screenshots/01-dashboard.png)

![Challenge creator](screenshots/02-challenge-creator.png)

![Challenge queue](screenshots/03-challenge-queue.png)

![Active challenge](screenshots/04-active-challenge.png)

![Submissions](screenshots/05-submissions.png)

![History](screenshots/06-history.png)

![Game catalog](screenshots/07-game-catalog.png)

![Administrators](screenshots/08-administrators.png)

![Settings](screenshots/09-settings.png)

Regenerate them with:

```powershell
cd admin-app
$env:QT_QPA_PLATFORM="windows"
python tests\capture_screens.py
```
