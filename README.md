# MindTrack

**Personal activity and wellbeing analytics.** Log what you do, rate your mood and energy each day, set weekly goals, and see which habits line up with feeling better.

CISC 450 course project, Ezana Asfaw, Hamza Omar, and Keri Gagnow.
Python 3 standard library only · SQLite · server-rendered HTML + SVG charts · no JavaScript framework.

![Overview](docs/screen-overview.png)

| Insights | Dark mode | Sign in |
|---|---|---|
| ![Insights](docs/screen-insights.png) | ![Dark](docs/screen-dark.png) | ![Sign in](docs/screen-signin.png) |

## Run it locally (about 30 seconds)

You need **Python 3.10 or newer**. Nothing to install.

```bash
git clone <this repository>
cd MindTrack
python app.py            # on macOS/Linux you may need: python3 app.py
```

Open **http://localhost:8000**, then click **Launch demo with sample data** (six weeks of realistic synthetic activity, no sign-up) or create your own profile. The database file (`mindtrack.db`) is created automatically on first run.

Run the tests (22 end-to-end tests, they use a throw-away database):

```bash
python -m unittest -v test_app
```

## What it does

| Area | Features |
|---|---|
| Accounts | Create a profile, sign in/out, delete profile and all its data. Passwords are salted PBKDF2; sessions are signed cookies; login attempts are throttled. |
| Activities | Add/rename/archive/delete activity types, log/edit/delete activities with notes and tags, filter by date, category, type, tag and note text, paginated history. |
| Check-ins | One mood + energy rating per day (1 to 5), editable, with a note. |
| Goals | Weekly minute targets for a category or one activity, live progress rings, edit/delete. |
| Analytics | Weekly/monthly time by category, mood & energy trend, activity streak, week-over-week change, a "with vs. without this activity" comparison, a weekday-by-hour activity heat map and plain-language insights. |
| Data | CSV export of activities and of check-ins. |
| Polish | Responsive layout (sidebar on desktop, tab bar on phones), light/dark theme that is remembered, time-zone aware "today", friendly validation messages, accessible forms. |

Insights are **descriptive, not causal**; the app says so wherever it shows a comparison, and only reports a pattern with at least three days on each side.

## How it is built

```
app.py                  HTTP layer: routing, sessions, CSRF, validation, redirects, static files
mindtrack/
  config.py             settings from environment variables, time-zone helpers
  security.py           password hashing, signed session tokens, login throttle
  db.py                 every SQL query (analytics, goals, history, export)
  seed.py               synthetic data for the demo profile
  views.py              page bodies (overview, activities, goals, insights, profile, sign-in)
  charts.py             SVG charts: trend, donut, rings, bars, heat map, mood faces
  ui.py                 HTML helpers, icons and the page shell
schema.sql              the database schema (8 tables)
static/                 style.css, app.js, self-hosted font (SIL OFL), favicon
test_app.py             end-to-end tests
make_schema.py / make_docs.py   generate the submission PDFs
submission/             PDFs and notes for the Canvas upload
```

### Database design

Eight tables; `docs/schema.png` (and `submission/schema.pdf`) is the Crow's Foot diagram.

![Schema](docs/schema.png)

Key decisions:

* **Composite keys that start with `user_id`.** Child tables reference `(user_id, id)`, so the database itself refuses a row that points at another profile's data. Every query also filters by `user_id`.
* **`activity_log_tag` is a junction table** for the many-to-many link between logs and tags.
* **Check-ins are unique per user and date** (the primary key), so saving twice updates the day.
* **A goal targets exactly one thing**: a `CHECK` makes `category_id` XOR `activity_type_id`; the week must be a Monday; partial unique indexes stop duplicate goals.
* **Types with history are archived, not deleted**, so old logs never lose their type.
* Duration counts toward the day an activity **started**. Mood comparisons use **distinct activity days**, so two walks in one day count once.

### Security notes

Parameterised SQL everywhere, HTML-escaped output, CSRF token on every form, `HttpOnly` + `SameSite` cookies (`Secure` when `HTTPS_ONLY=1`), a strict content-security policy (no inline scripts, everything from this origin), request-size limit and a login throttle. This is an educational project, not a medical product; use synthetic data for any public demo.

## Configuration

All optional. Set as environment variables.

| Variable | Default | Purpose |
|---|---|---|
| `PORT` / `HOST` | `8000` / `127.0.0.1` | Dev server address (`python app.py`) |
| `DATABASE_PATH` | `./mindtrack.db` | SQLite file. On a cloud host, point it at a persistent disk |
| `SECRET_KEY` | generated, saved beside the DB | Signs session cookies. Set a long random value in production |
| `HTTPS_ONLY` | off | Set to `1` behind HTTPS to mark cookies `Secure` |
| `APP_TIMEZONE` | `America/Chicago` | Fallback time zone; browsers report their own automatically |
| `DEMO_PROFILE_LIMIT` | `150` | Oldest anonymous demo profiles beyond this are deleted |
| `SQLITE_WAL` | off | `1` enables write-ahead logging (avoid on network file systems) |

## Deploy to the cloud

The app is one process plus one SQLite file, so any host that runs Python and keeps a small disk works. Check each host's current free-tier limits before relying on it.

**Option A: PythonAnywhere (free; files persist, always on).** Free accounts get one web app with a `*.pythonanywhere.com` HTTPS address and 512 MB of disk, but the app must be renewed by clicking "Run until 1 month from today" in the Web tab.

1. Push this project to GitHub (public, or add a token) and, in a PythonAnywhere **Bash console**: `git clone <repo> MindTrack`.
2. **Web** tab, then *Add a new web app*, *Manual configuration*, Python 3.10 or newer.
3. Open the **WSGI configuration file** link and replace its contents with:
   ```python
   import os, sys
   sys.path.insert(0, '/home/YOURUSERNAME/MindTrack')
   os.environ['SECRET_KEY'] = 'paste-a-long-random-string-here'
   os.environ['HTTPS_ONLY'] = '1'
   from app import application
   ```
4. Click **Reload**, then open `https://YOURUSERNAME.pythonanywhere.com`. Do not enable `SQLITE_WAL` there.

**Option B: Render** (`render.yaml` included). Use the paid *Starter* plan with the 1 GB disk if accounts must survive restarts. On Render's free plan the filesystem is wiped on restart/spin-down (about 15 minutes idle), so only the demo button is reliable.

**Option C: any Docker host** (Fly.io, Railway, Cloud Run, Koyeb): `Dockerfile` and `Procfile` are included. Mount a volume at `/data`.

Whichever you pick: open `/healthz` (should say `ok`), launch the demo, create a profile, restart the service and check the profile is still there.

## Demo

`submission/DEMO_SCRIPT.md` has a timed 5 to 7 minute live walkthrough and a 2 to 5 minute video outline.

## Credits

Font: Plus Jakarta Sans, SIL Open Font License (`static/fonts/OFL-LICENSE.txt`). Icons are drawn inline in `mindtrack/ui.py`. Generative AI assistance is documented in `submission/AIprompts`.
