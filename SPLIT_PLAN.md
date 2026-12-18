# 3-Day Progressive GitHub Push Plan

This repository uses a two-branch strategy so the **complete, working project** always stays intact on `full-project` while `main` receives clean, logical daily increments (Day 1 through Day 3) via `.github/workflows/daily-push.yml`.

## Branching Strategy

- **`full-project`**: Holds the complete finished application at all times. You can edit, test, and run the whole project here without broken imports or duplicate `day1/` / `day2/` / `day3/` folders.
- **`main`**: Starts with the repository bootstrap (`.gitignore`, workflow, and `.github/progress.json`). Each day, GitHub Actions copies only that day's planned files from `full-project` onto `main`, commits with `"Day X: <summary>"`, creates a `day-X` tag, and updates `.github/progress.json`.
- **Automatic Stop**: After Day 3 completes, `.github/progress.json` sets `"completed": true` so future cron runs exit cleanly without making changes.

---

## Exact 3-Day File Mapping

| Day | Focus | Files Included | Commit Message |
| :--- | :--- | :--- | :--- |
| **Bootstrap** *(initial `main`)* | Repo hygiene & automation | `.gitignore`, `.github/progress.json`, `.github/workflows/daily-push.yml` | `chore: initialize progressive 3-day release workflow` |
| **Day 1** | Setup, structure, docs, core foundation | `.env.example`, `requirements.txt`, `data/.gitkeep`, `README.md`, `SPLIT_PLAN.md`, `app/__init__.py`, `app/config.py` | `Day 1: Project setup, folder structure, README, and core config foundation` |
| **Day 2** | APIs, SQLite database & validation pipeline | `app/schemas.py`, `app/database.py`, `app/main.py` | `Day 2: Pydantic validation pipeline, SQLite storage, and FastAPI endpoints` |
| **Day 3** | Dashboard UI, tests & complete project | `dashboard.py`, `tests/__init__.py`, `tests/test_webhooks.py`, `tests/sample_requests.py`, `scripts/sync_main.ps1` | `Day 3: HookGuard Streamlit UI, pytest suite, sample script, and sync helper` |

---

## Security & Secret Verification

- `.env` and `.env.*` (except `.env.example`), `*.key`, `*.pem`, `*.p12`, and `secrets.*` are excluded by `.gitignore`.
- Runtime virtual environments (`.venv/`), caches (`__pycache__/`, `.pytest_cache/`), and SQLite database files (`data/*.db*`) are excluded by `.gitignore`.
- Only `.env.example` (containing non-secret localhost defaults) is committed.

---

## Working on the Whole Project Normally (During or After Day 3)

### Option A: After Day 3 finishes (normal single-branch workflow)
Once Day 3 completes, `main` has 100% of the project files and `.github/progress.json` has `"completed": true`. Work directly on `main` as usual:

```powershell
git checkout main
git pull origin main
# make edits anywhere in the project
git add .
git commit -m "feat: update pipeline"
git push origin main
```

### Option B: Sync the entire project to `main` anytime in one command
If you want to push the entire latest project from `full-project` onto `main` immediately (skipping remaining daily steps), run:

```powershell
.\scripts\sync_main.ps1
git push origin main
```
