
# MindTrack

**Personal Activity and Wellbeing Analytics System**

MindTrack is a database-driven web application that helps users track daily activities, monitor their mood and energy, set weekly goals, and understand patterns in their personal wellbeing.

Users can log activities such as studying, exercising, reading, and socializing. They can record daily mood and energy ratings, review activity history, and explore their progress through interactive charts and SQL-powered analytics.

**CISC 450 — Database Design | University of St. Thomas**

**Project Team:**
- Ezana Asfaw
- Hamza Omar
- Keri Gagnow

**Technologies:** Python 3, SQLite, SQL, HTML, CSS, JavaScript, and SVG charts.

---

## Live Application

**[Launch MindTrack](https://mindtrack-vqkd.onrender.com)**

MindTrack is deployed as a full-stack web application on Render.

To explore the system, select **Launch Demo** to access a profile containing synthetic activity and wellbeing records.

The demo includes activity history, mood and energy ratings, weekly goals, interactive charts, and personal analytics.

**Hosting note:** MindTrack uses Render's free hosting plan. The deployed SQLite database is stored on temporary disk space. User-created data may be lost when the service restarts, so the public deployment is intended for demonstration purposes.

## Application Screenshots

### Dashboard Overview

![MindTrack Dashboard](docs/screen-overview.png)

### Insights, Dark Mode, and Sign In

| Insights | Dark Mode | Sign In |
|---|---|---|
| ![Insights](docs/screen-insights.png) | ![Dark Mode](docs/screen-dark.png) | ![Sign In](docs/screen-signin.png) |

---

## Project Overview

MindTrack was developed for the CISC 450 Database Design course.

The project's main objective is to design and implement a relational database that supports a functional application.

The system demonstrates how relational tables, primary keys, foreign keys, SQL queries, and database constraints can support real-world data collection and analysis.

The application goes beyond a basic command-line interface by integrating the database with a responsive web dashboard.

### Main Objectives

- Design a relational database with connected tables.
- Store and manage user activity and wellbeing records.
- Implement create, read, update, and delete operations.
- Use SQL queries to summarize and analyze data.
- Track weekly activity goals and calculate progress.
- Compare historical activity patterns with mood and energy.
- Provide an interactive frontend for database operations.
- Demonstrate the application through a cloud deployment.

---

## Features

### 1. User Profiles

- Create a personal profile with a password.
- Sign in and sign out.
- Store user-specific activity and wellbeing records.
- Keep records separated between profiles.
- Delete a profile and its associated information.

Passwords are protected using salted PBKDF2 hashing.

### 2. Activity Management

- Create activity types such as Walking, Studying, or Reading.
- Assign activities to categories.
- Add activity records with dates, start times, and durations.
- Include optional notes and tags.
- Edit and delete activity records.
- Filter history by date, category, activity type, and tag.
- Archive activity types while preserving historical records.

### 3. Daily Wellbeing Check-ins

- Record mood ratings from 1 to 5.
- Record energy ratings from 1 to 5.
- Add optional daily comments.
- Update previously recorded check-ins.
- View mood and energy trends over time.

Each profile has one check-in record per date.

### 4. Weekly Goals

- Create weekly goals for activity categories or specific activity types.
- Set target minutes.
- Calculate completed minutes from activity records.
- Display progress toward each target.
- Edit and delete goals.

### 5. Analytics and Insights

- Total activity time by category.
- Weekly and monthly summaries.
- Daily mood and energy trends.
- Consecutive activity-day streaks.
- Week-over-week comparisons.
- Activity and mood associations.
- Activity distribution charts.
- Weekday and time-of-day activity heat maps.
- Recommendations based on recorded patterns and goals.

Analytics are descriptive rather than causal. An association between an activity and mood does not establish that the activity caused a mood change.

### 6. Data Export

- Export activity records to CSV.
- Export daily check-in records to CSV.
- Use exported data for additional analysis.

### 7. User Interface

- Responsive desktop and mobile layouts.
- Light and dark appearance modes.
- Dashboard summary cards.
- Interactive forms and navigation.
- SVG charts and visual progress indicators.
- Input validation and error messages.
- Demo profile populated with synthetic data.

---

## Database Design

MindTrack uses SQLite as its relational database management system.

The database consists of eight tables:

| Table | Purpose |
|---|---|
| `user_profile` | Stores user accounts and authentication information |
| `activity_category` | Stores general activity categories |
| `activity_type` | Stores user-defined activities |
| `activity_log` | Stores individual activity records |
| `activity_tag` | Stores user-defined activity tags |
| `activity_log_tag` | Connects activities with tags |
| `daily_check_in` | Stores daily mood and energy records |
| `weekly_goal` | Stores weekly activity targets |

### Crow's Foot Schema Diagram

![MindTrack Database Schema](docs/schema.png)

The complete database definition is available in [`schema.sql`](schema.sql).

### Important Database Design Decisions

**Primary and foreign keys**

Primary keys uniquely identify records, while foreign keys connect related tables.

**Composite primary keys**

Several user-specific tables use composite keys containing `user_id`. Composite foreign keys help prevent records from referencing data belonging to another profile.

**One-to-many relationships**

A user can have multiple activity records, daily check-ins, activity types, and weekly goals.

**Many-to-many relationships**

The `activity_log_tag` junction table connects activity logs and tags. One activity can have multiple tags, and a tag can appear on multiple activities.

**Database constraints**

The schema includes constraints that enforce valid ratings, activity durations, goal targets, and uniqueness rules.

**Historical data integrity**

Activity types with existing history can be archived instead of permanently deleted, preserving the meaning of older activity records.

---

## How the Application Works

MindTrack uses three connected layers:

### Frontend

HTML, CSS, JavaScript, and SVG components provide the interface users interact with.

Users can enter activities, submit daily check-ins, manage goals, and view results.

### Backend

Python handles application routing, requests, sessions, validation, and database operations.

The backend processes user input, executes SQL queries, and returns results to the frontend.

### Database

SQLite stores the relational data.

SQL queries retrieve records, join related tables, calculate activity totals, compare trends, and measure weekly goal progress.

### Example Workflow

1. A user signs in.
2. The user logs 30 minutes of walking.
3. Python validates the submitted information.
4. A new record is saved in the `activity_log` table.
5. SQL queries calculate updated activity totals.
6. The dashboard displays the results.
7. Weekly goal progress is recalculated using the saved activity records.

---

## Run MindTrack Locally

### Requirements

- Python 3.10 or newer
- Git
- A web browser

The local application uses Python's standard library and SQLite. No additional Python packages are required to run the local development server.

### Step 1 — Clone the Repository

Open a terminal and run:

```bash
git clone https://github.com/ezanaasfaw/MindTrack.git
cd MindTrack
```

### Step 2 — Start the Application

On Windows:

```bash
python app.py
```

On macOS or Linux, if necessary:

```bash
python3 app.py
```

### Step 3 — Open MindTrack

After the server starts, open:

**http://localhost:8000**

Select **Launch Demo** to explore synthetic sample data, or create a personal profile.

The SQLite database file (`mindtrack.db`) is created automatically when the application initializes.

**Important:** The localhost address works only while the Python application is running on your computer.

For the publicly deployed version, use:

**https://mindtrack-vqkd.onrender.com**

### Step 4 — Stop the Application

Return to the terminal and press:

`Ctrl + C`

---

## Run Automated Tests

MindTrack includes an automated test suite for its application workflows.

Run:

```bash
python -m unittest -v test_app
```

The test suite uses a temporary database so it does not modify the normal application database.

A successful run ends with:

```text
OK
```

The repository includes 22 end-to-end tests.

---

## Project Structure

```text
MindTrack/
|
|-- app.py
|-- schema.sql
|-- README.md
|-- requirements.txt
|-- render.yaml
|-- Dockerfile
|-- Procfile
|-- test_app.py
|
|-- mindtrack/
|   |-- __init__.py
|   |-- config.py
|   |-- security.py
|   |-- db.py
|   |-- seed.py
|   |-- views.py
|   |-- charts.py
|   |-- ui.py
|
|-- static/
|   |-- style.css
|   |-- app.js
|   |-- favicon.svg
|   |-- fonts/
|
|-- docs/
|   |-- schema.png
|   |-- screen-overview.png
|   |-- screen-insights.png
|   |-- screen-dark.png
|   |-- screen-signin.png
|
|-- submission/
|   |-- schema.pdf
|   |-- annotatedRequirements.pdf
|   |-- source.txt
|   |-- AIprompts.pdf
|   |-- reflection.pdf
|
|-- make_schema.py
|-- make_docs.py
```

The `submission/` section shows the intended final submission files. These documents must be completed and packaged separately for Canvas; they are not required for running the application.

### Main Source Files

| File | Description |
|---|---|
| `app.py` | Application entry point and HTTP routing |
| `schema.sql` | SQLite table definitions and constraints |
| `mindtrack/db.py` | SQL queries and database operations |
| `mindtrack/security.py` | Authentication and session security |
| `mindtrack/seed.py` | Synthetic demonstration data |
| `mindtrack/views.py` | Application page generation |
| `mindtrack/charts.py` | SVG charts and analytics visuals |
| `mindtrack/ui.py` | Shared interface components |
| `static/style.css` | Application styling |
| `static/app.js` | Client-side interactions |
| `test_app.py` | Automated tests |

---

## Security and Data Integrity

MindTrack includes several protective measures:

- Password hashing with PBKDF2.
- Signed session cookies.
- User-specific database relationships.
- Parameterized SQL queries.
- HTML output escaping.
- CSRF protection for forms.
- Login attempt throttling.
- Database validation constraints.

The application is an educational project and should not be treated as a medical or clinical system.

Use synthetic information when exploring the public demonstration.

---

## Cloud Deployment

MindTrack is deployed using Render.

**Live URL:** https://mindtrack-vqkd.onrender.com

**GitHub Repository:** https://github.com/ezanaasfaw/MindTrack

The deployment uses:

- Python backend.
- SQLite database.
- HTML, CSS, JavaScript, and SVG frontend.
- Gunicorn application server.
- Render web hosting.

### Deployment Configuration

The repository includes `render.yaml` with the configuration required to deploy the application.

The Render deployment uses an automatically assigned application port.

The application also provides a health-check endpoint:

`/healthz`

### Free Hosting Limitation

The free Render service does not provide persistent disk storage.

The deployed SQLite database may be reset when the service restarts or redeploys, and user-created information should not be considered permanent.

The demo profile can be recreated using synthetic information.

Persistent hosting would require a durable database or storage solution.

---

## Project Documentation and Submission

This project was developed for the CISC 450 Database Design course.

The final Canvas submission requires:

1. `schema.pdf` — Final Crow's Foot database diagram.
2. `source.txt` — GitHub repository link and running instructions.
3. `annotatedRequirements.pdf` — Requirements mapped to the database schema.
4. `AIprompts.pdf` — Documentation of generative AI use.
5. `reflection.pdf` — Human-written group reflection.

The five required files are submitted together as a ZIP file.

A separate 2–5 minute video demonstration is available as an additional extra-credit opportunity.

---

## Credits

**Project Team**

- Ezana Asfaw
- Hamza Omar
- Keri Gagnow

**Course:** CISC 450 — Database Design

**Institution:** University of St. Thomas

**Typography:** Plus Jakarta Sans, used under the SIL Open Font License.

**AI Assistance:** Generative AI tools were used during development. AI interactions and their roles in the project are documented in the required `AIprompts.pdf` submission.

---

**MindTrack — Turning daily activities into meaningful insights through relational database design.**
