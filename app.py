"""MindTrack WSGI application.

Run locally:   python app.py            (then open http://localhost:8000)
Run in cloud:  gunicorn app:application  (see README for hosting notes)

This file handles HTTP: routing, sessions, CSRF checks, form validation and redirects.
SQL lives in mindtrack/db.py, page markup in mindtrack/views.py and mindtrack/ui.py.
"""
import csv
import io
import os
import secrets
import sqlite3
from datetime import date, datetime
from http.cookies import CookieError, SimpleCookie
from socketserver import ThreadingMixIn
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, unquote
from wsgiref.simple_server import WSGIServer, make_server

from mindtrack import config, db, security, views
from mindtrack.seed import seed
from mindtrack.ui import card, layout, page_head

STATIC = config.ROOT / 'static'
STATIC_TYPES = {'.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
                '.svg': 'image/svg+xml', '.woff2': 'font/woff2'}
# Strict content security policy: everything is served from this origin (no CDNs, no inline scripts).
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "form-action 'self'; frame-ancestors 'none'; base-uri 'self'")
login_throttle = security.Throttle()


class UserError(ValueError):
    """Something the person typed was not acceptable. The message is shown to them as-is."""


# ----------------------------------------------------------------------------- input validation
def text(form, key, label, lo=1, hi=100):
    value = form.get(key, '').strip()
    if not lo <= len(value) <= hi:
        raise UserError('%s must be %d-%d characters.' % (label, lo, hi) if lo else '%s must be at most %d characters.' % (label, hi))
    return value


def integer(form, key, label, lo, hi):
    try:
        value = int(form.get(key, ''))
    except ValueError:
        raise UserError('%s must be a whole number.' % label)
    if not lo <= value <= hi:
        raise UserError('%s must be between %d and %d.' % (label, lo, hi))
    return value


def iso_date(form, key, label='Date'):
    try:
        return date.fromisoformat(form.get(key, ''))
    except ValueError:
        raise UserError('%s must be a valid date.' % label)


def clock_time(form, key):
    try:
        return datetime.strptime(form.get(key, ''), '%H:%M').strftime('%H:%M')
    except ValueError:
        try:
            return datetime.strptime(form.get(key, ''), '%H:%M:%S').strftime('%H:%M')
        except ValueError:
            raise UserError('Start time must be a valid time.')


def friendly(error):
    """Turn a raw SQLite constraint message into something a person can act on."""
    msg = str(error)
    if 'weekly_goal' in msg or 'goal_category' in msg or 'goal_type' in msg:  # check before activity_type: goals have that column too
        return 'You already have a goal for that target in that week.'
    if 'activity_type' in msg and 'UNIQUE' in msg:
        return 'You already have an activity type with that name (it may be archived).'
    if 'profile_name' in msg:
        return 'That profile name is already taken.'
    if 'FOREIGN KEY' in msg:
        return 'That selection is no longer available. Reload the page and try again.'
    return 'Those values were not accepted. Check them and try again.'


# ----------------------------------------------------------------------------- signed-in actions
# Each action receives (ctx, form) and returns (redirect_path, message_to_show).
def act_type(c, f):
    name, category = text(f, 'name', 'Activity name'), integer(f, 'category', 'Category', 1, 10 ** 6)
    if f.get('id'):
        if not c.d.execute('UPDATE activity_type SET type_name=?, category_id=? WHERE user_id=? AND activity_type_id=?',
                           (name, category, c.u, integer(f, 'id', 'Activity type', 1, 10 ** 9))).rowcount:
            raise UserError('Activity type not found.')
        return '/activities', 'Activity type updated.'
    c.d.execute('INSERT INTO activity_type VALUES (?,?,?,?,0)', (c.u, db.next_id(c.d, 'activity_type', 'activity_type_id', c.u), category, name))
    return '/activities', 'Added "%s".' % name


def act_archive(c, f):
    type_id = integer(f, 'id', 'Activity type', 1, 10 ** 9)
    if type_id in db.used_type_ids(c.d, c.u):  # history depends on it, so keep the row
        c.d.execute('UPDATE activity_type SET is_archived=1 WHERE user_id=? AND activity_type_id=?', (c.u, type_id))
        return '/activities', 'Archived. Past activity is kept.'
    c.d.execute('DELETE FROM activity_type WHERE user_id=? AND activity_type_id=?', (c.u, type_id))
    return '/activities', 'Activity type deleted.'


def act_restore(c, f):
    c.d.execute('UPDATE activity_type SET is_archived=0 WHERE user_id=? AND activity_type_id=?', (c.u, integer(f, 'id', 'Activity type', 1, 10 ** 9)))
    return '/activities', 'Activity type restored.'


def act_log(c, f):
    d, u = c.d, c.u
    type_id, old = integer(f, 'type', 'Activity', 1, 10 ** 9), f.get('id')
    row = d.execute('SELECT is_archived FROM activity_type WHERE user_id=? AND activity_type_id=?', (u, type_id)).fetchone()
    keeps_archived = old and d.execute('SELECT 1 FROM activity_log WHERE user_id=? AND log_id=? AND activity_type_id=?',
                                       (u, int(old), type_id)).fetchone()
    if not row or (row[0] and not keeps_archived):
        raise UserError('Choose an active activity type.')
    values = (type_id, iso_date(f, 'date').isoformat(), clock_time(f, 'time'), integer(f, 'minutes', 'Minutes', 1, 1440), text(f, 'notes', 'Notes', 0, 500))
    tags = []
    for raw in f.get('tags', '').split(','):
        tag = raw.strip().lstrip('#')
        if tag and tag.casefold() not in {t.casefold() for t in tags}:
            tags.append(tag)
    if len(tags) > 10 or any(len(t) > 30 for t in tags):
        raise UserError('Use at most 10 tags of up to 30 characters each.')
    if old:
        log_id = integer(f, 'id', 'Activity', 1, 10 ** 9)
        if not d.execute('UPDATE activity_log SET activity_type_id=?, activity_date=?, start_time=?, duration_minutes=?, notes=? '
                         'WHERE user_id=? AND log_id=?', (*values, u, log_id)).rowcount:
            raise UserError('Activity not found.')
        d.execute('DELETE FROM activity_log_tag WHERE user_id=? AND log_id=?', (u, log_id))
    else:
        log_id = db.next_id(d, 'activity_log', 'log_id', u)
        d.execute('INSERT INTO activity_log VALUES (?,?,?,?,?,?,?)', (u, log_id, *values))
    for tag in tags:  # tags are stored once per profile and linked through activity_log_tag
        d.execute('INSERT OR IGNORE INTO activity_tag VALUES (?,?,?)', (u, db.next_id(d, 'activity_tag', 'tag_id', u), tag))
        tag_id = d.execute('SELECT tag_id FROM activity_tag WHERE user_id=? AND tag_name=?', (u, tag)).fetchone()[0]
        d.execute('INSERT INTO activity_log_tag VALUES (?,?,?)', (u, log_id, tag_id))
    return '/activities', 'Activity updated.' if old else 'Activity logged.'


def act_delete_log(c, f):
    c.d.execute('DELETE FROM activity_log WHERE user_id=? AND log_id=?', (c.u, integer(f, 'id', 'Activity', 1, 10 ** 9)))
    return '/activities', 'Activity deleted.'


def act_checkin(c, f):
    c.d.execute('INSERT INTO daily_check_in VALUES (?,?,?,?,?) ON CONFLICT(user_id, check_in_date) DO UPDATE SET '
                'mood_rating=excluded.mood_rating, energy_rating=excluded.energy_rating, comment=excluded.comment',
                (c.u, iso_date(f, 'date').isoformat(), integer(f, 'mood', 'Mood', 1, 5), integer(f, 'energy', 'Energy', 1, 5), text(f, 'comment', 'Note', 0, 500)))
    return '/', 'Check-in saved.'


def act_goal(c, f):
    kind, _, ident = f.get('target', '').partition(':')
    if kind not in ('c', 't') or not ident.isdigit():
        raise UserError('Choose what the goal is for.')
    week = config.monday(iso_date(f, 'week', 'Week')).isoformat()  # any date is fine: snap to its Monday
    values = (week, integer(f, 'minutes', 'Target minutes', 1, 10080), int(ident) if kind == 'c' else None, int(ident) if kind == 't' else None)
    if f.get('id'):
        if not c.d.execute('UPDATE weekly_goal SET week_start_date=?, target_minutes=?, category_id=?, activity_type_id=? WHERE user_id=? AND goal_id=?',
                           (*values, c.u, integer(f, 'id', 'Goal', 1, 10 ** 9))).rowcount:
            raise UserError('Goal not found.')
        return '/goals', 'Goal updated.'
    c.d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)', (c.u, db.next_id(c.d, 'weekly_goal', 'goal_id', c.u), *values))
    return '/goals', 'Goal added.'


def act_delete_goal(c, f):
    c.d.execute('DELETE FROM weekly_goal WHERE user_id=? AND goal_id=?', (c.u, integer(f, 'id', 'Goal', 1, 10 ** 9)))
    return '/goals', 'Goal deleted.'


def act_delete_profile(c, f):
    db.delete_profile(c.d, c.u)
    c.sign_out = True
    return '/', 'Your profile and data were deleted.'


ACTIONS = {'/type': act_type, '/archive': act_archive, '/restore': act_restore, '/log': act_log, '/delete-log': act_delete_log,
           '/checkin': act_checkin, '/goal': act_goal, '/delete-goal': act_delete_goal, '/delete-profile': act_delete_profile}
BACK = {'/type': '/activities', '/archive': '/activities', '/restore': '/activities', '/log': '/activities', '/delete-log': '/activities',
        '/goal': '/goals', '/delete-goal': '/goals', '/checkin': '/', '/delete-profile': '/profile'}
PAGES = {'/': ('Overview', views.overview), '/activities': ('Activities', views.activities), '/goals': ('Goals', views.goals_page),
         '/insights': ('Insights', views.insights), '/profile': ('Profile', views.profile)}


# ----------------------------------------------------------------------------- CSV export
def csv_cell(value):
    """Prefix risky text with an apostrophe so spreadsheets never treat it as a formula."""
    return "'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else value


def export_csv(d, u, kind):
    out = io.StringIO()
    writer = csv.writer(out)
    if kind == 'checkins':
        writer.writerow(['date', 'mood', 'energy', 'note'])
        rows = [(r['check_in_date'], r['mood_rating'], r['energy_rating'], r['comment']) for r in reversed(db.checkins(d, u))]
        name = 'mindtrack-checkins.csv'
    else:
        writer.writerow(['date', 'time', 'activity', 'category', 'minutes', 'notes', 'tags'])
        rows, name = db.export_activities(d, u), 'mindtrack-activities.csv'
    writer.writerows([[csv_cell(v) for v in row] for row in rows])
    return out.getvalue(), name


# ----------------------------------------------------------------------------- static files
def read_static(path):
    """Return (bytes, content_type, cache_control) for an allowed static file, otherwise None."""
    name = path.lstrip('/')
    allowed = name in ('style.css', 'app.js', 'favicon.svg') or (name.startswith('fonts/') and name.endswith('.woff2') and '/' not in name[6:] and '..' not in name)
    target = STATIC / name
    if not allowed or not target.is_file():
        return None
    cache = 'public, max-age=604800, immutable' if name.startswith('fonts/') else 'no-cache'
    return target.read_bytes(), STATIC_TYPES[target.suffix], cache


# ----------------------------------------------------------------------------- the WSGI entry point
def application(env, start_response):
    method, path = env.get('REQUEST_METHOD', 'GET'), env.get('PATH_INFO') or '/'
    cookie_out = []

    def respond(body, status='200 OK', ctype='text/html; charset=utf-8', extra=()):
        headers = [('Content-Type', ctype), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('X-Frame-Options', 'DENY'),
                   ('Referrer-Policy', 'same-origin'), ('Content-Security-Policy', CSP)]
        start_response(status, headers + cookie_out + list(extra))
        return [body.encode() if isinstance(body, str) else body]

    def set_cookie(name, value, max_age=None, http_only=True):
        parts = ['%s=%s' % (name, value), 'Path=/', 'SameSite=Lax']
        parts += ['HttpOnly'] if http_only else []
        parts += ['Max-Age=%d' % max_age] if max_age is not None else []
        parts += ['Secure'] if config.HTTPS_ONLY else []
        cookie_out.append(('Set-Cookie', '; '.join(parts)))

    def redirect(where, flash=''):
        if flash:
            set_cookie('flash', quote(flash, safe=''), 30)
        return respond('', '303 See Other', extra=[('Location', where)])

    if method not in ('GET', 'HEAD', 'POST'):
        return respond('Method not allowed', '405 Method Not Allowed', 'text/plain')
    if method != 'POST':
        if path == '/healthz':
            return respond('ok', ctype='text/plain')
        static = read_static(path)
        if static:
            body, ctype, cache = static
            start_response('200 OK', [('Content-Type', ctype), ('Cache-Control', cache), ('X-Content-Type-Options', 'nosniff')])
            return [body]

    cookies = SimpleCookie()
    try:
        cookies.load(env.get('HTTP_COOKIE', ''))
    except CookieError:  # a malformed cookie from some other site on this host name
        cookies = SimpleCookie()
    cookie = lambda name: cookies[name].value if name in cookies else ''
    now = config.now(unquote(cookie('tz')))
    query = {k: v[-1] for k, v in parse_qs(env.get('QUERY_STRING', ''), keep_blank_values=True).items()}
    flash = unquote(cookie('flash'))
    if flash:
        set_cookie('flash', '', 0)

    form = {}
    if method == 'POST':
        try:
            size = int(env.get('CONTENT_LENGTH') or 0)
            if size > 65536:
                return respond('Request too large', '413 Payload Too Large', 'text/plain')
            form = {k: v[-1] for k, v in parse_qs(env['wsgi.input'].read(size).decode(), keep_blank_values=True).items()}
        except (ValueError, UnicodeError, KeyError):
            return respond('Invalid request', '400 Bad Request', 'text/plain')

    client = (env.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or env.get('REMOTE_ADDR', '-'))
    with db.connect() as d:
        # Who is this? A valid, unexpired, signed token whose profile still exists.
        session = security.read_token(cookie('session'))
        profile = db.profile_row(d, session[0]) if session else None
        user_id, csrf = (session[0], session[1]) if profile else (None, cookie('guest') or secrets.token_hex(16))
        if session and not profile:
            set_cookie('session', '', 0)
        if not user_id and cookie('guest') != csrf:
            set_cookie('guest', csrf)
        if method == 'POST' and not secrets.compare_digest(form.get('csrf', ''), csrf):
            if not user_id:  # expired session, or cookies are blocked
                return redirect('/', 'Your session expired or cookies are blocked. Please try again.')
            return respond('Invalid form token. Go back, reload the page and try again.', '403 Forbidden', 'text/plain')

        try:
            if not user_id:  # ---------------------------------------------- signed-out visitors
                if method == 'POST' and path in ('/register', '/login', '/demo'):
                    new_id = None
                    name, password = form.get('name', '').strip(), form.get('password', '')
                    if path == '/demo':
                        name = 'Demo-' + secrets.token_hex(4)
                        new_id = d.execute('INSERT INTO user_profile(profile_name, password_hash) VALUES (?,?)', (name, security.NO_PASSWORD)).lastrowid
                        seed(d, new_id, now.date())
                        db.prune_demo_profiles(d, config.DEMO_PROFILE_LIMIT)
                    elif path == '/register':
                        if not 1 <= len(name) <= 60 or not 8 <= len(password) <= 128:
                            raise UserError('Use a profile name (up to 60 characters) and a password of 8-128 characters.')
                        new_id = d.execute('INSERT INTO user_profile(profile_name, password_hash) VALUES (?,?)', (name, security.hash_password(password))).lastrowid
                    else:
                        if login_throttle.blocked(client):
                            raise UserError('Too many failed attempts. Wait a few minutes and try again.')
                        row = d.execute('SELECT * FROM user_profile WHERE profile_name=?', (name,)).fetchone()
                        if not row:
                            security.hash_password(password)  # same work either way, so timing does not reveal valid names
                        if not row or not security.verify_password(row['password_hash'], password):
                            login_throttle.record_failure(client)
                            raise UserError('That profile name and password do not match.')
                        login_throttle.reset(client)
                        new_id = row['user_id']
                    set_cookie('session', security.make_token(new_id), config.SESSION_SECONDS)
                    return redirect('/', 'Welcome to your demo. Explore freely.' if path == '/demo' else 'Welcome to MindTrack.' if path == '/register' else 'Signed in.')
                if method == 'POST':
                    return respond('Not found', '404 Not Found', 'text/plain')
                return respond(layout(views.auth(csrf), title='Sign in', flash=flash))

            # ------------------------------------------------------------------ signed-in people
            ctx = SimpleNamespace(d=d, u=user_id, user={'name': profile[0], 'demo': profile[1] == security.NO_PASSWORD}, today=now.date(),
                                  now=now, csrf=csrf, q=query, sign_out=False)
            if method == 'POST':
                if path == '/logout':
                    set_cookie('session', '', 0)
                    return redirect('/', 'Signed out.')
                if path not in ACTIONS:
                    return respond('Not found', '404 Not Found', 'text/plain')
                d.execute('BEGIN IMMEDIATE')  # one writer at a time, so per-user id allocation cannot race
                where, message = ACTIONS[path](ctx, form)
                if ctx.sign_out:
                    set_cookie('session', '', 0)
                return redirect(where, message)

            if path == '/export':
                body, filename = export_csv(d, user_id, query.get('kind'))
                return respond(body, ctype='text/csv; charset=utf-8', extra=[('Content-Disposition', 'attachment; filename="%s"' % filename)])
            if path not in PAGES:
                page = page_head('Page not found', 'That page does not exist.') + card('', '<p><a class="btn primary" href="/">Back to overview</a></p>')
                return respond(layout(page, ctx.user, 'Not found', path, csrf), '404 Not Found')
            title, view = PAGES[path]
            return respond(layout(view(ctx), ctx.user, title, path, csrf, flash))

        except (UserError, sqlite3.IntegrityError, sqlite3.OperationalError) as error:  # ---- friendly failures
            d.rollback()
            message = str(error) if isinstance(error, UserError) else 'The database is busy. Please try again.' if isinstance(error, sqlite3.OperationalError) else friendly(error)
            if not user_id:
                return respond(layout(views.auth(csrf, message, 'up' if path == '/register' else 'in'), title='Sign in'), '400 Bad Request')
            page = page_head('That did not save', message) + card('', '<p><a class="btn primary" href="%s">Go back and fix it</a></p>' % BACK.get(path, '/'))
            return respond(layout(page, {'name': profile[0], 'demo': profile[1] == security.NO_PASSWORD}, 'Not saved', path, csrf), '400 Bad Request')


db.init()


class ThreadedServer(ThreadingMixIn, WSGIServer):
    """Handle each request on its own thread so one slow request does not block the others."""
    daemon_threads = True


def main():
    host, port = os.environ.get('HOST', '127.0.0.1'), int(os.environ.get('PORT', '8000'))
    with make_server(host, port, application, server_class=ThreadedServer) as server:
        print('MindTrack running at http://localhost:%d  (Ctrl+C to stop)' % port, flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
