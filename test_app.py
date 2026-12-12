"""End-to-end tests. Run with:  python -m unittest -v test_app

The tests call the WSGI application directly (no network) against a throw-away database,
so they never touch real data. Each test signs in with a fresh demo profile.
"""
import io
import os
import re
import tempfile
import unittest
import urllib.parse
from pathlib import Path

TEMP = tempfile.TemporaryDirectory()
os.environ['DATABASE_PATH'] = str(Path(TEMP.name) / 'test.db')
os.environ['SECRET_KEY'] = 'test-only-secret'
import app  # noqa: E402  (must come after the environment is set)
from mindtrack import config, db, security  # noqa: E402


class Client:
    """A tiny browser: keeps cookies, follows nothing, returns status/body/headers."""

    def __init__(self, tz='America/Chicago'):
        self.cookies = {'tz': tz}

    def call(self, path='/', data=None, remote='10.0.0.1'):
        path_only, _, query = path.partition('?')
        raw = urllib.parse.urlencode(data or {}).encode()
        env = {'PATH_INFO': path_only, 'QUERY_STRING': query, 'REQUEST_METHOD': 'POST' if data is not None else 'GET',
               'CONTENT_LENGTH': str(len(raw)), 'wsgi.input': io.BytesIO(raw), 'REMOTE_ADDR': remote,
               'HTTP_COOKIE': '; '.join('%s=%s' % kv for kv in self.cookies.items())}
        info = {}
        body = b''.join(app.application(env, lambda status, headers: info.update(status=status, headers=headers)))
        for key, value in info['headers']:
            if key == 'Set-Cookie':
                name, _, rest = value.partition('=')
                val = rest.split(';')[0]
                if 'Max-Age=0' in value:
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = val
        info['body'] = body.decode('utf-8', 'replace')
        info['code'] = int(info['status'].split()[0])
        info['location'] = next((v for k, v in info['headers'] if k == 'Location'), '')
        return info

    @property
    def csrf(self):
        session = security.read_token(self.cookies.get('session', ''))
        return session[1] if session else self.cookies.get('guest', '')

    def post(self, path, **fields):
        return self.call(path, {'csrf': self.csrf, **fields})


def demo_client():
    c = Client()
    c.call('/')  # receives the guest cookie
    assert c.post('/demo')['code'] == 303
    return c


class AppTests(unittest.TestCase):
    def setUp(self):
        self.c = demo_client()
        self.uid = security.read_token(self.c.cookies['session'])[0]
        self.today = config.today('America/Chicago').isoformat()
        self.week = config.monday(config.today('America/Chicago')).isoformat()

    def type_id(self, name):
        with db.connect() as d:
            return d.execute('SELECT activity_type_id FROM activity_type WHERE user_id=? AND type_name=?', (self.uid, name)).fetchone()[0]

    # ---- pages & static -------------------------------------------------------------------
    def test_every_page_renders(self):
        for path in ['/', '/?period=month', '/activities', '/goals', '/insights', '/insights?period=month', '/profile', '/export', '/export?kind=checkins']:
            self.assertEqual(self.c.call(path)['code'], 200, path)
        self.assertEqual(self.c.call('/nope')['code'], 404)

    def test_static_files_and_health(self):
        for path in ['/style.css', '/app.js', '/favicon.svg', '/fonts/plus-jakarta-sans-latin-wght-normal.woff2', '/healthz']:
            self.assertEqual(Client().call(path)['code'], 200, path)
        for path in ['/fonts/../app.py', '/mindtrack/db.py', '/schema.sql']:
            body = Client().call(path)['body']
            self.assertNotIn('WSGI application', body, path)      # source files are never served
            self.assertNotIn('CREATE TABLE', body, path)

    def test_security_headers(self):
        r = self.c.call('/')
        headers = dict(r['headers'])
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        self.assertIn("default-src 'self'", headers['Content-Security-Policy'])

    # ---- accounts -------------------------------------------------------------------------
    def test_register_login_logout(self):
        c = Client(); c.call('/')
        self.assertEqual(c.post('/register', name='Test User', password='short')['code'], 400)
        self.assertEqual(c.post('/register', name='Test User', password='longenough1')['code'], 303)
        self.assertEqual(c.post('/logout')['code'], 303)
        self.assertIn('Sign in', c.call('/')['body'])
        bad = c.post('/login', name='Test User', password='wrong-password')
        self.assertEqual(bad['code'], 400); self.assertIn('do not match', bad['body'])
        self.assertEqual(c.post('/login', name='test user', password='longenough1')['code'], 303)  # names are case-insensitive
        self.assertIn('Good', c.call('/')['body'])
        dup = Client(); dup.call('/')
        r = dup.post('/register', name='TEST USER', password='longenough1')
        self.assertEqual(r['code'], 400); self.assertIn('already taken', r['body'])

    def test_login_throttle(self):
        c = Client(); c.call('/')
        for _ in range(8):
            c.post('/login', name='nobody', password='whatever123', )
        # the throttle keys on client address; use a distinct one for this check
        t = Client(); t.call('/')
        codes = [t.call('/login', {'csrf': t.csrf, 'name': 'nobody', 'password': 'x' * 9}, remote='9.9.9.9')['code'] for _ in range(9)]
        self.assertTrue(all(code == 400 for code in codes))
        self.assertIn('Too many', t.call('/login', {'csrf': t.csrf, 'name': 'nobody', 'password': 'x' * 9}, remote='9.9.9.9')['body'])
        app.login_throttle.reset('9.9.9.9'); app.login_throttle.reset('10.0.0.1')

    def test_csrf_and_session_checks(self):
        self.assertEqual(self.c.call('/log', {'csrf': 'wrong'})['code'], 403)
        self.assertEqual(self.c.call('/checkin', {})['code'], 403)
        c = Client(); c.call('/')
        r = c.call('/checkin', {'csrf': 'x', 'mood': 3})  # signed out
        self.assertEqual(r['code'], 303)
        tampered = dict(self.c.cookies); tampered['session'] = tampered['session'][:-4] + 'beef'
        other = Client(); other.cookies = tampered
        self.assertIn('Sign in', other.call('/')['body'])

    def test_deleted_profile_session_is_ignored(self):
        with db.connect() as d:
            db.delete_profile(d, self.uid)
        self.assertEqual(self.c.call('/')['code'], 200)
        self.assertIn('Sign in', self.c.call('/')['body'])

    def test_data_is_isolated_between_profiles(self):
        self.c.post('/type', name='SecretHobby', category=1)
        other = demo_client()
        self.assertNotIn('SecretHobby', other.call('/activities')['body'])
        self.assertNotIn('SecretHobby', other.call('/export')['body'])
        # Using another profile's type id must be rejected, not silently accepted.
        tid = self.type_id('SecretHobby')
        r = other.post('/log', type=tid + 100, date=self.today, time='10:00', minutes=10)
        self.assertEqual(r['code'], 400)

    # ---- activity types & logs ------------------------------------------------------------
    def test_type_lifecycle(self):
        self.assertEqual(self.c.post('/type', name='Cycling', category=1)['code'], 303)
        tid = self.type_id('Cycling')
        dup = self.c.post('/type', name='cycling', category=1)
        self.assertEqual(dup['code'], 400); self.assertIn('already have an activity type', dup['body'])
        self.assertEqual(self.c.post('/type', id=tid, name='Cycling 2', category=2)['code'], 303)
        self.assertEqual(self.c.post('/archive', id=tid)['code'], 303)          # unused -> deleted
        self.assertNotIn('Cycling 2', self.c.call('/activities')['body'])
        walking = self.type_id('Walking')
        self.assertEqual(self.c.post('/archive', id=walking)['code'], 303)      # used -> archived
        self.assertIn('archived', self.c.call('/activities')['body'])
        self.assertEqual(self.c.post('/log', type=walking, date=self.today, time='10:00', minutes=10)['code'], 400)
        self.assertEqual(self.c.post('/restore', id=walking)['code'], 303)
        self.assertEqual(self.c.post('/log', type=walking, date=self.today, time='10:00', minutes=10)['code'], 303)

    def test_log_create_edit_filter_delete(self):
        tid = self.type_id('Reading')
        r = self.c.post('/log', type=tid, date=self.today, time='07:15', minutes=42, notes='zebra-note', tags='Quiet, #focus, quiet')
        self.assertEqual(r['code'], 303)
        page = self.c.call('/activities?tag=quiet&q=zebra')['body']
        self.assertIn('zebra-note', page); self.assertIn('42 min', page)
        self.assertEqual(page.count('#Quiet'), 1)  # duplicate tag ignored (case-insensitive)
        self.assertNotIn('zebra-note', self.c.call('/activities?q=nomatchxyz')['body'])
        with db.connect() as d:
            log_id = d.execute("SELECT log_id FROM activity_log WHERE user_id=? AND notes='zebra-note'", (self.uid,)).fetchone()[0]
        self.assertEqual(self.c.post('/log', id=log_id, type=tid, date=self.today, time='08:00', minutes=50, notes='edited-note', tags='')['code'], 303)
        page = self.c.call('/activities?q=edited')['body']
        self.assertIn('edited-note', page); self.assertIn('50 min', page)
        self.assertEqual(self.c.post('/delete-log', id=log_id)['code'], 303)
        self.assertNotIn('edited-note', self.c.call('/activities')['body'])

    def test_log_validation(self):
        tid = self.type_id('Reading')
        good = dict(type=tid, date=self.today, time='10:00', minutes=30)
        for bad in [dict(minutes=0), dict(minutes=1441), dict(minutes='abc'), dict(date='2026-13-45'), dict(time='25:99'), dict(notes='x' * 501), dict(tags=','.join('t%d' % i for i in range(11)))]:
            self.assertEqual(self.c.post('/log', **{**good, **bad})['code'], 400, bad)
        r = self.c.post('/log', **{**good, 'notes': '<script>alert(1)</script>'})
        self.assertEqual(r['code'], 303)
        page = self.c.call('/activities')['body']
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertIn('&lt;script&gt;', page)

    # ---- check-ins ------------------------------------------------------------------------
    def test_checkin_upsert_and_validation(self):
        self.assertEqual(self.c.post('/checkin', date=self.today, mood=5, energy=4, comment='great')['code'], 303)
        self.assertEqual(self.c.post('/checkin', date=self.today, mood=2, energy=1, comment='')['code'], 303)
        with db.connect() as d:
            rows = d.execute('SELECT mood_rating, energy_rating FROM daily_check_in WHERE user_id=? AND check_in_date=?', (self.uid, self.today)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [(2, 1)])  # one row per day: second save updated it
        for bad in [dict(mood=6), dict(mood=0), dict(energy='x'), dict(date='nope')]:
            self.assertEqual(self.c.post('/checkin', **{'date': self.today, 'mood': 3, 'energy': 3, **bad})['code'], 400, bad)
        self.assertIn('Update check-in', self.c.call('/')['body'])

    # ---- goals ----------------------------------------------------------------------------
    def test_goals(self):
        tid = self.type_id('Cooking')
        self.assertEqual(self.c.post('/goal', target='t:%d' % tid, week=self.today, minutes=60)['code'], 303)  # any date snaps to Monday
        dup = self.c.post('/goal', target='t:%d' % tid, week=self.week, minutes=90)
        self.assertEqual(dup['code'], 400); self.assertIn('already have a goal', dup['body'])
        with db.connect() as d:
            goal = next(g for g in db.goals(d, self.uid) if g['activity_type_id'] == tid)
            self.assertEqual(goal['week_start_date'], self.week)
            before = goal['completed']
        self.c.post('/log', type=tid, date=self.today, time='18:00', minutes=45)
        with db.connect() as d:
            after = next(g for g in db.goals(d, self.uid) if g['activity_type_id'] == tid)['completed']
        self.assertEqual(after - before, 45)
        self.assertEqual(self.c.post('/goal', id=goal['goal_id'], target='t:%d' % tid, week=self.week, minutes=120)['code'], 303)
        for bad in [dict(target='x:1'), dict(target='c:'), dict(minutes=0), dict(minutes=99999), dict(week='bad')]:
            self.assertEqual(self.c.post('/goal', **{'target': 'c:6', 'week': '2020-01-06', 'minutes': 30, **bad})['code'], 400, bad)
        self.assertEqual(self.c.post('/delete-goal', id=goal['goal_id'])['code'], 303)

    # ---- analytics ------------------------------------------------------------------------
    def test_streak_and_week_math(self):
        from datetime import date
        days = {'2026-12-11', '2026-12-10', '2026-12-09', '2026-12-05'}
        self.assertEqual(db.streak(days, date(2026, 12, 11)), 3)
        self.assertEqual(db.streak(days, date(2026, 12, 12)), 3)   # today not logged yet: counts from yesterday
        self.assertEqual(db.streak(days, date(2026, 12, 14)), 0)
        self.assertEqual(config.monday(date(2026, 12, 13)).isoformat(), '2026-12-07')  # Sunday belongs to the week that began Monday

    def test_associations_count_each_day_once(self):
        c = Client(); c.call('/'); c.post('/register', name='Assoc', password='longenough1')
        uid = security.read_token(c.cookies['session'])[0]
        c.post('/type', name='Run', category=1)
        with db.connect() as d:
            tid = d.execute('SELECT activity_type_id FROM activity_type WHERE user_id=?', (uid,)).fetchone()[0]
        for day, mood, runs in [('2026-03-02', 5, 2), ('2026-03-03', 3, 0), ('2026-03-04', 3, 0)]:
            c.post('/checkin', date=day, mood=mood, energy=3)
            for i in range(runs):
                c.post('/log', type=tid, date=day, time='0%d:00' % (6 + i), minutes=20)
        with db.connect() as d:
            row = db.associations(d, uid)[0]
        self.assertEqual((row['days_with'], row['days_without']), (1, 2))   # two runs on one day = one day
        self.assertAlmostEqual(row['mood_with'], 5); self.assertAlmostEqual(row['mood_without'], 3)

    def test_heatmap_buckets(self):
        c = Client(); c.call('/'); c.post('/register', name='Heat', password='longenough1')
        uid = security.read_token(c.cookies['session'])[0]
        c.post('/type', name='Run', category=1)
        with db.connect() as d:
            tid = d.execute('SELECT activity_type_id FROM activity_type WHERE user_id=?', (uid,)).fetchone()[0]
        c.post('/log', type=tid, date='2026-12-07', time='09:30', minutes=25)   # a Monday, 08:00-10:00 block (index 4)
        with db.connect() as d:
            grid = db.heatmap(d, uid, config.date.fromisoformat('2026-12-01'), config.date.fromisoformat('2026-12-31'))
        self.assertEqual(grid[0][4], 25)
        self.assertEqual(sum(map(sum, grid)), 25)

    # ---- export, demo, profile ------------------------------------------------------------
    def test_csv_export_is_safe_and_scoped(self):
        tid = self.type_id('Reading')
        self.c.post('/log', type=tid, date=self.today, time='12:00', minutes=5, notes='=HYPERLINK("http://evil")')
        body = self.c.call('/export')['body']
        self.assertTrue(body.startswith('date,time,activity,category,minutes,notes,tags'))
        self.assertIn("'=HYPERLINK", body)
        self.assertNotIn(',=HYPERLINK', body)
        self.assertTrue(self.c.call('/export?kind=checkins')['body'].startswith('date,mood,energy,note'))
        r = self.c.call('/export')
        self.assertIn('attachment', dict(r['headers'])['Content-Disposition'])

    def test_demo_profiles_are_pruned(self):
        old = config.DEMO_PROFILE_LIMIT
        config.DEMO_PROFILE_LIMIT = 3
        try:
            for _ in range(5):
                demo_client()
            with db.connect() as d:
                n = d.execute("SELECT COUNT(*) FROM user_profile WHERE password_hash='!'").fetchone()[0]
                orphans = d.execute('SELECT COUNT(*) FROM activity_log WHERE user_id NOT IN (SELECT user_id FROM user_profile)').fetchone()[0]
            self.assertLessEqual(n, 3); self.assertEqual(orphans, 0)
        finally:
            config.DEMO_PROFILE_LIMIT = old

    def test_demo_cannot_log_in_with_password(self):
        with db.connect() as d:
            name = db.profile_row(d, self.uid)[0]
        c = Client(); c.call('/')
        for pw in ['!', '', 'anything-at-all']:
            self.assertEqual(c.post('/login', name=name, password=pw or 'x' * 8)['code'], 400)

    def test_delete_profile_removes_everything(self):
        self.assertEqual(self.c.post('/delete-profile')['code'], 303)
        with db.connect() as d:
            for table in ['user_profile', 'activity_type', 'activity_log', 'daily_check_in', 'weekly_goal', 'activity_tag', 'activity_log_tag']:
                self.assertEqual(d.execute('SELECT COUNT(*) FROM %s WHERE user_id=?' % table, (self.uid,)).fetchone()[0], 0, table)
        self.assertIn('Sign in', self.c.call('/')['body'])

    def test_timezone_cookie_controls_today(self):
        c = Client(tz='Pacific/Kiritimati'); c.call('/')   # UTC+14: usually a different date than Chicago
        c.post('/demo')
        expected = config.today('Pacific/Kiritimati').isoformat()
        self.assertIn('value="%s"' % expected, c.call('/')['body'])
        bad = Client(tz='../../etc/passwd'); bad.call('/')
        self.assertEqual(bad.call('/')['code'], 200)

    def test_empty_profile_pages_do_not_crash(self):
        c = Client(); c.call('/'); c.post('/register', name='Empty One', password='longenough1')
        for path in ['/', '/activities', '/goals', '/insights', '/profile', '/export', '/export?kind=checkins']:
            self.assertEqual(c.call(path)['code'], 200, path)


if __name__ == '__main__':
    unittest.main()
