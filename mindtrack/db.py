"""All SQL lives here: connection handling, id allocation and the analytics queries.

Every table that holds personal data has a `user_id` column, and every query below filters
on it, so one profile can never read or change another profile's rows.
"""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from .config import DB_PATH, ROOT, SQLITE_WAL


class Connection(sqlite3.Connection):
    """`with connect() as d:` commits (or rolls back on error) and then closes the connection."""

    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


def connect():
    d = sqlite3.connect(DB_PATH, factory=Connection, timeout=10)
    d.row_factory = sqlite3.Row
    d.execute('PRAGMA foreign_keys=ON')  # SQLite leaves foreign keys off unless asked
    return d


def init():
    """Create the schema (idempotent) from schema.sql."""
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with connect() as d:
        if SQLITE_WAL:
            d.execute('PRAGMA journal_mode=WAL')
        d.executescript((ROOT / 'schema.sql').read_text())


def iso(value):
    return value.isoformat() if isinstance(value, date) else value


def next_id(d, table, column, user_id):
    """Per-user sequence number. Tables use (user_id, id) composite keys, so ids restart at 1 per profile."""
    return d.execute('SELECT COALESCE(MAX(%s),0)+1 FROM %s WHERE user_id=?' % (column, table),
                     (user_id,)).fetchone()[0]


# --------------------------------------------------------------------------- profiles
def profile_row(d, user_id):
    """(profile_name, password_hash) or None if the profile no longer exists."""
    return d.execute('SELECT profile_name, password_hash FROM user_profile WHERE user_id=?', (user_id,)).fetchone()


def delete_profile(d, user_id):
    """Remove a profile and everything it owns (children first, to satisfy foreign keys)."""
    for table in ('activity_log_tag', 'weekly_goal', 'activity_log', 'activity_tag',
                  'daily_check_in', 'activity_type', 'user_profile'):
        d.execute('DELETE FROM %s WHERE user_id=?' % table, (user_id,))


def prune_demo_profiles(d, keep):
    """Anonymous demo profiles pile up on a public site; keep only the newest `keep`."""
    old = d.execute("SELECT user_id FROM user_profile WHERE password_hash='!' "
                    'ORDER BY user_id DESC LIMIT -1 OFFSET ?', (keep,)).fetchall()
    for row in old:
        delete_profile(d, row[0])


def counts(d, user_id):
    one = lambda sql: d.execute(sql, (user_id,)).fetchone()[0]
    return {'logs': one('SELECT COUNT(*) FROM activity_log WHERE user_id=?'),
            'checkins': one('SELECT COUNT(*) FROM daily_check_in WHERE user_id=?'),
            'types': one('SELECT COUNT(*) FROM activity_type WHERE user_id=?'),
            'goals': one('SELECT COUNT(*) FROM weekly_goal WHERE user_id=?')}


# --------------------------------------------------------------------------- lookups
def categories(d):
    return d.execute('SELECT * FROM activity_category ORDER BY category_id').fetchall()


def activity_types(d, user_id):
    return d.execute('SELECT t.*, c.category_name FROM activity_type t '
                     'JOIN activity_category c USING(category_id) '
                     'WHERE t.user_id=? ORDER BY t.is_archived, t.type_name', (user_id,)).fetchall()


def used_type_ids(d, user_id):
    """Activity types referenced by a log or goal: these are archived instead of deleted."""
    rows = d.execute('SELECT activity_type_id FROM activity_log WHERE user_id=? UNION '
                     'SELECT activity_type_id FROM weekly_goal WHERE user_id=? AND activity_type_id IS NOT NULL',
                     (user_id, user_id))
    return {r[0] for r in rows}


# --------------------------------------------------------------------------- activity summaries
def total_minutes(d, user_id, lo, hi):
    """Minutes logged on days in [lo, hi). Duration counts toward the day the activity started."""
    return d.execute('SELECT COALESCE(SUM(duration_minutes),0) FROM activity_log '
                     'WHERE user_id=? AND activity_date>=? AND activity_date<?',
                     (user_id, iso(lo), iso(hi))).fetchone()[0]


def category_minutes(d, user_id, lo, hi):
    return d.execute('SELECT c.category_id, c.category_name, SUM(l.duration_minutes) AS minutes '
                     'FROM activity_log l '
                     'JOIN activity_type t USING(user_id, activity_type_id) '
                     'JOIN activity_category c USING(category_id) '
                     'WHERE l.user_id=? AND l.activity_date>=? AND l.activity_date<? '
                     'GROUP BY c.category_id ORDER BY minutes DESC',
                     (user_id, iso(lo), iso(hi))).fetchall()


def daily_minutes(d, user_id, lo, hi):
    rows = d.execute('SELECT activity_date, SUM(duration_minutes) FROM activity_log '
                     'WHERE user_id=? AND activity_date>=? AND activity_date<? GROUP BY activity_date',
                     (user_id, iso(lo), iso(hi)))
    return {r[0]: r[1] for r in rows}


def active_days(d, user_id):
    return {r[0] for r in d.execute('SELECT DISTINCT activity_date FROM activity_log WHERE user_id=?', (user_id,))}


def streak(days, today):
    """Consecutive active days ending today (or yesterday, if today has no activity yet)."""
    cursor = today if today.isoformat() in days else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def heatmap(d, user_id, lo, hi):
    """7x12 grid of minutes: rows Monday..Sunday, columns are two-hour blocks from midnight."""
    grid = [[0] * 12 for _ in range(7)]
    rows = d.execute("SELECT CAST(strftime('%w', activity_date) AS INTEGER), "
                     'CAST(substr(start_time, 1, 2) AS INTEGER), SUM(duration_minutes) '
                     'FROM activity_log WHERE user_id=? AND activity_date>=? AND activity_date<? '
                     'GROUP BY 1, 2', (user_id, iso(lo), iso(hi)))
    for sunday_first, hour, minutes in rows:
        grid[(sunday_first + 6) % 7][min(hour // 2, 11)] += minutes
    return grid


# --------------------------------------------------------------------------- check-ins
def avg_ratings(d, user_id, lo, hi):
    row = d.execute('SELECT AVG(mood_rating), AVG(energy_rating) FROM daily_check_in '
                    'WHERE user_id=? AND check_in_date>=? AND check_in_date<?',
                    (user_id, iso(lo), iso(hi))).fetchone()
    return row[0], row[1]


def checkins(d, user_id, limit=None):
    sql = 'SELECT * FROM daily_check_in WHERE user_id=? ORDER BY check_in_date DESC'
    return d.execute(sql + (' LIMIT %d' % limit if limit else ''), (user_id,)).fetchall()


def checkin_on(d, user_id, day):
    return d.execute('SELECT * FROM daily_check_in WHERE user_id=? AND check_in_date=?',
                     (user_id, iso(day))).fetchone()


# --------------------------------------------------------------------------- goals
def goals(d, user_id):
    """Every weekly goal with the minutes completed toward it so far.

    A goal targets either a whole category or a single activity type; matching logs inside the
    goal's Monday-to-Sunday week are summed.
    """
    return d.execute('''
        SELECT g.*, COALESCE(c.category_name, t.type_name) AS name,
               COALESCE((SELECT SUM(l.duration_minutes)
                           FROM activity_log l
                           JOIN activity_type a ON a.user_id = l.user_id AND a.activity_type_id = l.activity_type_id
                          WHERE l.user_id = g.user_id
                            AND l.activity_date >= g.week_start_date
                            AND l.activity_date <  date(g.week_start_date, '+7 days')
                            AND (g.activity_type_id = l.activity_type_id OR g.category_id = a.category_id)), 0) AS completed
          FROM weekly_goal g
          LEFT JOIN activity_category c ON c.category_id = g.category_id
          LEFT JOIN activity_type t ON t.user_id = g.user_id AND t.activity_type_id = g.activity_type_id
         WHERE g.user_id = ?
         ORDER BY g.week_start_date DESC, name''', (user_id,)).fetchall()


# --------------------------------------------------------------------------- associations
def associations(d, user_id):
    """Average mood/energy on check-in days WITH vs WITHOUT each activity type.

    `days` holds each (type, date) once, so several logs of one type on a day count once.
    These are descriptive comparisons, not proof that an activity causes a change.
    """
    return d.execute('''
        WITH days AS (SELECT DISTINCT user_id, activity_type_id, activity_date
                        FROM activity_log WHERE user_id = ?)
        SELECT t.type_name,
               SUM(a.activity_date IS NOT NULL)                         AS days_with,
               AVG(CASE WHEN a.activity_date IS NOT NULL THEN c.mood_rating END)   AS mood_with,
               AVG(CASE WHEN a.activity_date IS NULL     THEN c.mood_rating END)   AS mood_without,
               AVG(CASE WHEN a.activity_date IS NOT NULL THEN c.energy_rating END) AS energy_with,
               AVG(CASE WHEN a.activity_date IS NULL     THEN c.energy_rating END) AS energy_without,
               SUM(a.activity_date IS NULL)                             AS days_without
          FROM activity_type t
          JOIN daily_check_in c ON c.user_id = t.user_id
          LEFT JOIN days a ON a.user_id = t.user_id
                          AND a.activity_type_id = t.activity_type_id
                          AND a.activity_date = c.check_in_date
         WHERE t.user_id = ?
         GROUP BY t.activity_type_id, t.type_name
         ORDER BY mood_with DESC''', (user_id, user_id)).fetchall()


# --------------------------------------------------------------------------- history
def _like(text):
    return '%' + text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def history(d, user_id, filters, limit=25, offset=0):
    """Filtered activity history (newest first). Returns (rows, total_matching)."""
    where, args = ['l.user_id=?'], [user_id]
    rules = [('from', 'l.activity_date>=?', None), ('to', 'l.activity_date<=?', None),
             ('category', 't.category_id=?', None), ('type', 't.activity_type_id=?', None),
             ('tag', 'EXISTS (SELECT 1 FROM activity_log_tag j JOIN activity_tag a USING(user_id, tag_id) '
                     'WHERE j.user_id=l.user_id AND j.log_id=l.log_id AND a.tag_name=?)', None),
             ('q', "l.notes LIKE ? ESCAPE '\\'", _like)]
    for key, clause, transform in rules:
        value = (filters.get(key) or '').strip()
        if value:
            where.append(clause)
            args.append(transform(value) if transform else value)
    base = ('FROM activity_log l JOIN activity_type t USING(user_id, activity_type_id) '
            'JOIN activity_category c USING(category_id) WHERE ' + ' AND '.join(where))
    total = d.execute('SELECT COUNT(*) ' + base, args).fetchone()[0]
    rows = d.execute(
        'SELECT l.*, t.type_name, c.category_id, c.category_name, '
        '(SELECT group_concat(a.tag_name, ", ") FROM activity_log_tag j '
        ' JOIN activity_tag a USING(user_id, tag_id) '
        ' WHERE j.user_id=l.user_id AND j.log_id=l.log_id) AS tags ' + base +
        ' ORDER BY l.activity_date DESC, l.start_time DESC, l.log_id DESC LIMIT ? OFFSET ?',
        args + [limit, offset]).fetchall()
    return rows, total


def export_activities(d, user_id):
    return d.execute(
        'SELECT l.activity_date, l.start_time, t.type_name, c.category_name, l.duration_minutes, l.notes, '
        '(SELECT group_concat(a.tag_name, ";") FROM activity_log_tag j JOIN activity_tag a USING(user_id, tag_id) '
        ' WHERE j.user_id=l.user_id AND j.log_id=l.log_id) '
        'FROM activity_log l JOIN activity_type t USING(user_id, activity_type_id) '
        'JOIN activity_category c USING(category_id) WHERE l.user_id=? '
        'ORDER BY l.activity_date, l.start_time', (user_id,)).fetchall()
