# MindTrack
CISC 450 • Ezana Asfaw and Hamza Omar

Personal activity and wellbeing analytics. Eight relational tables; Python WSGI backend, SQLite, responsive HTML/CSS. No external dependencies for local execution. Synthetic demo profiles are isolated. Associations are descriptive, not causal.

## Run locally
Python 3.10+ required. Clone this repository, open its directory, run `python app.py`, and visit http://localhost:8000. Click Launch demo or create a profile. Run `python -m unittest -v test_app` to verify the workflow. The database is initialized automatically. Do not commit real data or secrets.

## Deploy
Use a Python-capable host with persistent storage (e.g. Render web service with persistent disk). Install gunicorn (`pip install -r requirements.txt`), start `gunicorn --workers 1 --bind 0.0.0.0:$PORT app:application`. Set `DATABASE_PATH` to a file on the persistent disk, `SECRET_KEY` to a long random secret, and `HTTPS_ONLY=1`. Enable HTTPS. Verify persistence after restart. Hosting may require payment; no cloud deployment has been performed. SQLite is intentional for simple setup; a hosted backend and HTML frontend qualify for the top tier if successfully deployed and evaluated. Use synthetic data only for public demo. This is an educational prototype, not a production health service.

## Design
Composite foreign keys isolate user-owned records. Check-ins are unique per user/date. Goals target exactly one category or activity type, start Monday, and cannot duplicate a target in a week. Archived types retain history. Category changes recategorize historical logs. Duration is attributed to the start date. Mood comparisons use distinct activity days to avoid double counting. Streak includes today or yesterday if today is not yet logged. CSV contains personal activity records.

## Demo
Create a synthetic profile, show dashboard, add an activity type and tagged log, filter history, enter check-in, set a goal, show goal progress and insights, export CSV. Show schema and SQL query in the repository. Sign out. Use a 5–7 minute live demo and 2–5 minute recorded video.
