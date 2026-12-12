"""Page bodies. Each function receives a context `c` (database handle, user id, today, csrf token,
query-string values) and returns the HTML placed inside the page shell by ui.layout()."""
from datetime import date, timedelta
from urllib.parse import urlencode

from . import charts, db
from .config import monday
from .ui import (card, chip, esc, field, form, hidden, icon, logo, options, page_head, select)

PAGE_SIZE = 20


# ----------------------------------------------------------------------------- small helpers
def nice_date(iso_date):
    d = date.fromisoformat(iso_date)
    return '%s, %s %d' % (d.strftime('%a'), d.strftime('%b'), d.day)


def period_range(today, period):
    """[start, end) for 'week' (Monday-based) or 'month' (calendar month)."""
    if period == 'month':
        first = today.replace(day=1)
        return first, (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return monday(today), monday(today) + timedelta(days=7)


def fmt_hours(minutes):
    return '%.1f h' % (minutes / 60) if minutes else '0 h'


def fmt_rating(value):
    return '-' if value is None else '%.1f' % value


def delta(current, previous, digits=1, unit=''):
    """'+0.3 vs last week' with an up/down class; neutral text when there is nothing to compare."""
    if current is None or previous is None:
        return '<span class="delta">No comparison yet</span>'
    diff = current - previous
    if abs(diff) < 0.05 * (10 ** -(digits - 1)):
        return '<span class="delta">No change vs last week</span>'
    return '<span class="delta %s">%s%.*f%s vs last week</span>' % ('up' if diff > 0 else 'down', '+' if diff > 0 else '', digits, diff, unit)


def stat(ic, label, value, note, tone):
    return ('<div class="card stat"><span class="stat-ic %s">%s</span><span class="stat-label">%s</span>'
            '<strong>%s</strong>%s</div>') % (tone, icon(ic), esc(label), esc(value), note)


def segmented(options_list, current, param='period'):
    return '<div class="seg" role="group">%s</div>' % ''.join(
        '<a href="?%s=%s"%s>%s</a>' % (param, key, ' class="on" aria-current="true"' if key == current else '', label)
        for key, label in options_list)


def empty(message, link='', link_text=''):
    return '<div class="empty">%s<p>%s</p>%s</div>' % (
        icon('info'), esc(message), '<a class="btn ghost small" href="%s">%s</a>' % (link, link_text) if link else '')


def category_legend(parts, total):
    return '<ul class="legend">%s</ul>' % ''.join(
        '<li><span class="dot" style="background:%s"></span><span>%s</span><b>%s</b></li>' % (
            colour, esc(name), '%d min' % minutes if minutes < 120 else fmt_hours(minutes))
        for name, minutes, colour in parts)


# ----------------------------------------------------------------------------- check-in form
def checkin_form(c, existing):
    saved = existing['mood_rating'] if existing else None
    saved_e = existing['energy_rating'] if existing else None
    mood = ''.join('<input type="radio" name="mood" id="mood-%d" value="%d" required%s><label for="mood-%d">%s<span>%s</span></label>'
                   % (i, i, ' checked' if saved == i else '', i, charts.face(i, 38), charts.MOOD_WORDS[i - 1]) for i in range(1, 6))
    energy = ''.join('<input type="radio" name="energy" id="energy-%d" value="%d" required%s><label for="energy-%d"><span class="bolts">%s%s</span><span>%s</span></label>'
                     % (i, i, ' checked' if saved_e == i else '', i, '<i class="on"></i>' * i, '<i></i>' * (5 - i), charts.ENERGY_WORDS[i - 1]) for i in range(1, 6))
    body = ('<form method="post" action="/checkin">%s<fieldset class="scale"><legend>Mood</legend>%s</fieldset>'
            '<fieldset class="scale energy"><legend>Energy</legend>%s</fieldset>'
            '<div class="two">%s%s</div><button class="btn primary wide">%s</button></form>') % (
        hidden('csrf', c.csrf), mood, energy,
        field('date', 'Date', 'date', c.today.isoformat(), 'required'),
        field('comment', 'Note (optional)', 'text', existing['comment'] if existing and existing['comment'] else '', 'maxlength="500" placeholder="Anything worth remembering?"'),
        'Update check-in' if existing else 'Save check-in')
    return card('How are you today?', body, 'checkin', sub='Updating a date replaces that day\'s check-in.' if existing else 'Takes about three seconds.')


# ----------------------------------------------------------------------------- overview
def overview(c):
    d, u, today = c.d, c.u, c.today
    wk = monday(today)
    nxt, prev = wk + timedelta(days=7), wk - timedelta(days=7)
    period = 'month' if c.q.get('period') == 'month' else 'week'
    lo, hi = period_range(today, period)

    minutes, p_minutes = db.total_minutes(d, u, wk, nxt), db.total_minutes(d, u, prev, wk)
    mood, energy = db.avg_ratings(d, u, wk, nxt)
    p_mood, p_energy = db.avg_ratings(d, u, prev, wk)
    days = db.active_days(d, u)
    run = db.streak(days, today)

    greeting = 'Good morning' if c.now.hour < 12 else 'Good afternoon' if c.now.hour < 18 else 'Good evening'
    name = 'there' if c.user['demo'] else c.user['name']
    head = page_head('%s, %s' % (greeting, name), '%s · Here is how your week is going.' % c.now.strftime('%A, %B %d').replace(' 0', ' '))
    stats = '<div class="stats">%s%s%s%s</div>' % (
        stat('clock', 'Time this week', fmt_hours(minutes), delta(minutes, p_minutes if p_minutes else None, 0, ' min'), 'teal'),
        stat('heart', 'Average mood', fmt_rating(mood), delta(mood, p_mood), 'rose'),
        stat('zap', 'Average energy', fmt_rating(energy), delta(energy, p_energy), 'violet'),
        stat('flame', 'Activity streak', '%d day%s' % (run, '' if run == 1 else 's'),
             '<span class="delta">%s</span>' % ('Log something today to keep it going' if run and today.isoformat() not in days else 'Consecutive active days'), 'amber'))

    # Mood & energy trend (latest 14 check-ins) beside the check-in form.
    recent = list(reversed(db.checkins(d, u, 14)))
    trend_body = (charts.trend_chart(recent) + '<div class="key"><span><i class="k mood"></i>Mood</span><span><i class="k energy"></i>Energy</span></div>'
                  if recent else empty('Save your first check-in to see trends here.'))
    trend = card('Mood & energy', trend_body, 'span-8', sub='Latest %d check-in%s' % (len(recent), '' if len(recent) == 1 else 's') if recent else 'Ratings from 1 to 5')
    today_checkin = db.checkin_on(d, u, today)
    row_b = trend + checkin_form(c, today_checkin).replace('class="card checkin"', 'class="card checkin span-4"')

    # This week's mood faces.
    by_date = {r['check_in_date']: r for r in db.checkins(d, u, 30)}
    cells = ''
    for i in range(7):
        day = wk + timedelta(days=i)
        row = by_date.get(day.isoformat())
        face = charts.face(row['mood_rating'], 34, decorative=False) if row else '<span class="face-empty"></span>'
        cells += '<div class="wd%s%s">%s<span>%s</span></div>' % (' today' if day == today else '', ' future' if day > today else '', face, charts.DAY_NAMES[i])
    done = sum(1 for i in range(7) if (wk + timedelta(days=i)).isoformat() in by_date)
    week_card = card('Your week', '<div class="week-faces">%s</div>' % cells, 'span-4',
                     sub='%d check-in%s so far this week' % (done, '' if done == 1 else 's'))

    # Daily minutes bars.
    per_day = db.daily_minutes(d, u, wk, nxt)
    values = [per_day.get((wk + timedelta(days=i)).isoformat(), 0) for i in range(7)]
    bars_card = card('Time by day', charts.week_bars(values, today.weekday()), 'span-4', sub='Minutes logged this week')

    # Category share.
    cats = db.category_minutes(d, u, lo, hi)
    parts = [(r['category_name'], r['minutes'], charts.category_color(r['category_id'])) for r in cats]
    total = sum(p[1] for p in parts)
    cat_body = ('<div class="donut-wrap">%s%s</div>' % (charts.donut(parts, fmt_hours(total), 'total'), category_legend(parts, total))
                if parts else empty('Nothing logged %s yet.' % ('this month' if period == 'month' else 'this week'), '/activities', 'Log an activity'))
    cat_card = card('Where your time goes', cat_body, 'span-4',
                    action=segmented([('week', 'Week'), ('month', 'Month')], period))

    # Goals for the current week.
    goal_rows = [g for g in db.goals(d, u) if g['week_start_date'] == wk.isoformat()][:4]
    goal_html = ''.join(
        '<li>%s<div><strong>%s</strong><small>%d of %d min</small></div></li>' % (
            charts.ring(min(100, round(100 * g['completed'] / g['target_minutes'])), 52, 6), esc(g['name']), g['completed'], g['target_minutes'])
        for g in goal_rows)
    goal_card = card('Weekly goals', '<ul class="goal-list">%s</ul>' % goal_html if goal_rows else empty('No goals for this week.', '/goals', 'Set a goal'),
                     'span-4', action='<a class="link-sm" href="/goals">Manage</a>')

    # Recent activity.
    rows, _ = db.history(d, u, {}, 5)
    recent_html = ''.join(
        '<li><span class="dot" style="background:%s"></span><div><strong>%s</strong><small>%s · %s</small></div><b>%d min</b></li>' % (
            charts.category_color(r['category_id']), esc(r['type_name']), nice_date(r['activity_date']), esc(r['start_time']), r['duration_minutes'])
        for r in rows)
    recent_card = card('Recent activity', '<ul class="feed">%s</ul>' % recent_html if rows else empty('No activity yet.', '/activities', 'Log your first activity'),
                       'span-4', action='<a class="link-sm" href="/activities">View all</a>')

    cal_card = card(today.strftime('%B %Y'), charts.month_calendar(today, days) + '<p class="cal-note"><i class="dot on"></i> Active day</p>', 'span-4')
    if c.user['demo']:
        head += '<div class="notice">%s<span>You are exploring a demo profile filled with sample data. Everything you add stays on this profile only.</span></div>' % icon('info')
    return head + stats + '<div class="board">%s%s%s%s%s%s%s</div>' % (row_b, week_card, bars_card, cat_card, goal_card, recent_card, cal_card)


# ----------------------------------------------------------------------------- activities
def _type_list(c, types, cats, used):
    out = ''
    for t in types:
        archived = bool(t['is_archived'])
        can_delete = t['activity_type_id'] not in used
        actions = form('type', hidden('id', t['activity_type_id']) + field('name', 'Name', 'text', t['type_name'], 'required maxlength="100"')
                       + select('category', 'Category', options(cats, 'category_id', 'category_name', t['category_id'])), c.csrf, 'Save changes')
        if archived:
            actions += form('restore', hidden('id', t['activity_type_id']), c.csrf, 'Restore', 'ghost')
        actions += form('archive', hidden('id', t['activity_type_id']), c.csrf, 'Delete' if can_delete else 'Archive', 'danger',
                        'Delete this activity type?' if can_delete else 'Archive this type? Its history is kept.')
        out += ('<details class="type%s"><summary><span class="dot" style="background:%s"></span><span class="grow">%s</span><small>%s</small>%s</summary>'
                '<div class="row-body">%s</div></details>') % (' archived' if archived else '', charts.category_color(t['category_id']), esc(t['type_name']),
                                                              esc(t['category_name']) + (' · archived' if archived else ''), icon('chevron', 'chev'), actions)
    return out


def _history_row(c, r, types):
    choices = [t for t in types if not t['is_archived'] or t['activity_type_id'] == r['activity_type_id']]
    tags = ''.join('<span class="tag">#%s</span>' % esc(t) for t in (r['tags'] or '').split(', ') if t)
    edit = form('log', hidden('id', r['log_id'])
                + select('type', 'Activity', options(choices, 'activity_type_id', 'type_name', r['activity_type_id']))
                + '<div class="two">%s%s</div><div class="two">%s%s</div>' % (
                    field('date', 'Date', 'date', r['activity_date'], 'required'), field('time', 'Start', 'time', r['start_time'], 'required'),
                    field('minutes', 'Minutes', 'number', r['duration_minutes'], 'min="1" max="1440" required'), field('notes', 'Notes', 'text', r['notes'], 'maxlength="500"'))
                + field('tags', 'Tags (comma separated)', 'text', (r['tags'] or '').replace(', ', ', '), 'maxlength="200"'), c.csrf, 'Save changes')
    delete = form('delete-log', hidden('id', r['log_id']), c.csrf, 'Delete', 'danger', 'Delete this activity?')
    return ('<details class="log"><summary><span class="when">%s<small>%s</small></span><span class="what"><span class="dot" style="background:%s"></span>%s</span>'
            '<span class="mins">%d min</span><span class="meta">%s<em>%s</em></span>%s</summary><div class="row-body">%s%s</div></details>') % (
        nice_date(r['activity_date']), esc(r['start_time']), charts.category_color(r['category_id']), esc(r['type_name']), r['duration_minutes'],
        tags, esc(r['notes']), icon('chevron', 'chev'), edit, delete)


def activities(c):
    d, u = c.d, c.u
    cats, types, used = db.categories(d), db.activity_types(d, u), db.used_type_ids(d, u)
    active = [t for t in types if not t['is_archived']]
    head = page_head('Activities', 'Log your time, organise it into types and look back over your history.',
                     '<a class="btn ghost small" href="/export" download>%s Export CSV</a>' % icon('download'))

    if active:
        log_body = form('log', select('type', 'Activity', options(active, 'activity_type_id', 'type_name'))
                        + '<div class="two">%s%s</div>' % (field('date', 'Date', 'date', c.today.isoformat(), 'required'), field('time', 'Start time', 'time', c.now.strftime('%H:%M'), 'required'))
                        + field('minutes', 'Minutes', 'number', 30, 'min="1" max="1440" required')
                        + field('notes', 'Notes', 'text', '', 'maxlength="500" placeholder="Optional"')
                        + field('tags', 'Tags (comma separated)', 'text', '', 'maxlength="200" placeholder="focus, outdoors"'), c.csrf, 'Log activity', cls='stack')
    else:
        log_body = empty('Add an activity type first, then you can log time against it.')
    log_card = card('Log activity', log_body, 'span-6')

    add = form('type', field('name', 'New activity type', 'text', '', 'required maxlength="100" placeholder="e.g. Swimming"')
               + select('category', 'Category', options(cats, 'category_id', 'category_name')), c.csrf, 'Add type', cls='inline')
    types_card = card('Activity types', add + '<div class="type-list">%s</div>' % _type_list(c, types, cats, used), 'span-6',
                      sub='Types in use are archived instead of deleted, so your history stays intact.')

    # History with filters + pagination.
    keys = ('from', 'to', 'category', 'type', 'tag', 'q')
    filters = {k: c.q.get(k, '') for k in keys}
    try:
        page = max(1, int(c.q.get('page', '1')))
    except ValueError:
        page = 1
    rows, total = db.history(d, u, filters, PAGE_SIZE, (page - 1) * PAGE_SIZE)
    flt = ('<form class="filters" method="get" action="/activities">%s%s%s%s%s%s<button class="btn ghost">%s Filter</button></form>' % (
        field('from', 'From', 'date', filters['from']), field('to', 'To', 'date', filters['to']),
        select('category', 'Category', '<option value="">All</option>' + options(cats, 'category_id', 'category_name', filters['category'])),
        select('type', 'Type', '<option value="">All</option>' + options(types, 'activity_type_id', 'type_name', filters['type'])),
        field('tag', 'Tag', 'text', filters['tag'], 'placeholder="any"'), field('q', 'Search notes', 'search', filters['q'], 'placeholder="keyword"'), icon('search')))
    listing = ''.join(_history_row(c, r, types) for r in rows) or empty('No activities match.' if any(filters.values()) else 'Nothing logged yet.')
    qs = urlencode({k: v for k, v in filters.items() if v})
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    pager = ''
    if pages > 1:
        link = lambda p, text, on: ('<a class="btn ghost small" href="/activities?%s">%s</a>' % ((qs + '&' if qs else '') + 'page=%d' % p, text)) if on else '<span class="btn ghost small off">%s</span>' % text
        pager = '<div class="pager">%s<span>Page %d of %d · %d activities</span>%s</div>' % (link(page - 1, 'Previous', page > 1), page, pages, total, link(page + 1, 'Next', page < pages))
    hist = card('History', flt + '<div class="log-list">%s</div>' % listing + pager, 'span-12',
                sub='%d activit%s' % (total, 'y' if total == 1 else 'ies'))
    return head + '<div class="board">%s%s%s</div>' % (log_card, types_card, hist)


# ----------------------------------------------------------------------------- goals
def goals_page(c):
    d, u, today = c.d, c.u, c.today
    cats, types = db.categories(d), [t for t in db.activity_types(d, u) if not t['is_archived']]
    wk = monday(today).isoformat()

    def targets(selected=''):
        out = ''
        for kind, rows, key, label_key, label in (('c', cats, 'category_id', 'category_name', 'Category'), ('t', types, 'activity_type_id', 'type_name', 'Activity')):
            out += ''.join('<option value="%s:%s"%s>%s: %s</option>' % (kind, r[key], ' selected' if selected == '%s:%s' % (kind, r[key]) else '', label, esc(r[label_key])) for r in rows)
        return out

    head = page_head('Weekly goals', 'Set a target for a category or a single activity and watch it fill up through the week.')
    new = form('goal', select('target', 'Target', targets()) + '<div class="two">%s%s</div>' % (
        field('week', 'Week of', 'date', wk, 'required'), field('minutes', 'Target minutes', 'number', 150, 'min="1" max="10080" required')),
        c.csrf, 'Add goal', cls='stack')
    new_card = card('New goal', new + '<p class="hint">Pick any date: the goal covers that date\'s Monday to Sunday.</p>', 'span-4')

    cards = ''
    for g in db.goals(d, u):
        pct = min(100, round(100 * g['completed'] / g['target_minutes']))
        left = g['target_minutes'] - g['completed']
        target = ('c:%s' % g['category_id']) if g['category_id'] else ('t:%s' % g['activity_type_id'])
        start = date.fromisoformat(g['week_start_date'])
        status = 'Goal met' if left <= 0 else '%d min to go' % left
        label = 'This week' if g['week_start_date'] == wk else 'Week of %s %d' % (start.strftime('%b'), start.day)
        edit = form('goal', hidden('id', g['goal_id']) + select('target', 'Target', targets(target))
                    + '<div class="two">%s%s</div>' % (field('week', 'Week of', 'date', g['week_start_date'], 'required'), field('minutes', 'Minutes', 'number', g['target_minutes'], 'min="1" max="10080" required')),
                    c.csrf, 'Save changes') + form('delete-goal', hidden('id', g['goal_id']), c.csrf, 'Delete', 'danger', 'Delete this goal?')
        cards += ('<article class="card goal%s">%s<div><h3>%s</h3><p>%s</p><small>%d / %d min · %s</small></div>'
                  '<details><summary>Edit</summary><div class="row-body">%s</div></details></article>') % (
            ' met' if left <= 0 else '', charts.ring(pct, 84, 9), esc(g['name']), label, g['completed'], g['target_minutes'], status, edit)
    grid = '<div class="goal-grid span-8">%s</div>' % cards if cards else card('', empty('No goals yet. Add your first one.'), 'span-8')
    return head + '<div class="board">%s%s</div>' % (new_card, grid)


# ----------------------------------------------------------------------------- insights
def _pair(label, a, b):
    """Two bars (with vs without an activity) on a 1-5 scale."""
    bar = lambda v, cls: '<div class="pair-row"><span>%s</span><div class="track"><i class="%s" style="width:%d%%"></i></div><b>%s</b></div>' % (
        'With' if cls == 'with' else 'Without', cls, 0 if v is None else round(v / 5 * 100), fmt_rating(v))
    return '<div class="pair"><small>%s</small>%s%s</div>' % (label, bar(a, 'with'), bar(b, 'without'))


def insights(c):
    d, u, today = c.d, c.u, c.today
    wk = monday(today)
    period = 'month' if c.q.get('period') == 'month' else 'week'
    lo, hi = period_range(today, period)
    assoc = db.associations(d, u)
    goal_rows = [g for g in db.goals(d, u) if g['week_start_date'] == wk.isoformat()]
    run = db.streak(db.active_days(d, u), today)

    # Plain-language notes. Comparisons need at least three days on each side to be shown as a pattern.
    notes = []
    if not db.checkin_on(d, u, today):
        notes.append(('Check in today', 'You have not recorded mood and energy for today yet. More check-ins make the comparisons below more reliable.'))
    for g in goal_rows:
        if g['completed'] < g['target_minutes']:
            notes.append(('%s goal' % g['name'], '%d minutes left to reach your target this week.' % (g['target_minutes'] - g['completed'])))
    for r in assoc:
        if r['days_with'] >= 3 and r['days_without'] >= 3 and r['mood_with'] is not None and r['mood_without'] is not None and r['mood_with'] > r['mood_without']:
            notes.append((r['type_name'], 'Mood averages %.1f on days you log this, compared with %.1f on days you do not (%d vs %d check-in days). It is an association, not proof of cause.'
                          % (r['mood_with'], r['mood_without'], r['days_with'], r['days_without'])))
    if run >= 3:
        notes.append(('%d-day streak' % run, 'You have been active %d days in a row. Nice consistency.' % run))
    notes_html = ''.join('<article class="note">%s<div><strong>%s</strong><p>%s</p></div></article>' % (icon('bulb'), esc(t), esc(s)) for t, s in notes)
    notes_card = card('What stands out', '<div class="notes">%s</div>' % notes_html if notes else empty('Record a few more check-ins and activities and patterns will show up here.'), 'span-12',
                      sub='Suggestions based only on your own records.')

    # With / without comparison per activity type.
    items = ''
    shown = [r for r in assoc if r['days_with']]
    for r in shown:
        enough = r['days_with'] >= 3 and r['days_without'] >= 3
        items += ('<article class="assoc%s"><header><h3>%s</h3><span class="muted">%d days with · %d without%s</span></header>%s%s</article>' % (
            '' if enough else ' faint', esc(r['type_name']), r['days_with'], r['days_without'], '' if enough else ' · too few to compare',
            _pair('Mood', r['mood_with'], r['mood_without']), _pair('Energy', r['energy_with'], r['energy_without'])))
    assoc_card = card('Mood and energy with each activity', '<div class="assoc-grid">%s</div>' % items if items else empty('Log activities on days you also check in to compare them.'),
                      'span-12', sub='Average rating out of 5 on check-in days. Descriptive only: other things change day to day.')

    # Heat map over the last eight weeks.
    grid = db.heatmap(d, u, wk - timedelta(days=49), wk + timedelta(days=7))
    heat_card = card('When you are active', charts.heatmap(grid) if any(any(r) for r in grid) else empty('Log a few activities to see your rhythm.'), 'span-7',
                     sub='Minutes by weekday and start time, last 8 weeks')

    # Category share for the chosen period.
    cats = db.category_minutes(d, u, lo, hi)
    top = max((r['minutes'] for r in cats), default=1)
    bars = ''.join('<div class="hbar"><span>%s</span><div class="track"><i style="width:%d%%;background:%s"></i></div><b>%s</b></div>' % (
        esc(r['category_name']), round(100 * r['minutes'] / top), charts.category_color(r['category_id']), '%d min' % r['minutes']) for r in cats)
    cat_card = card('Time by category', bars or empty('Nothing logged in this period.'), 'span-5', action=segmented([('week', 'This week'), ('month', 'This month')], period))
    head = page_head('Insights', 'Patterns from your own activity and check-ins.')
    return head + '<div class="board">%s%s%s%s</div>' % (notes_card, assoc_card, heat_card, cat_card)


# ----------------------------------------------------------------------------- profile
def profile(c):
    n = db.counts(c.d, c.u)
    head = page_head('Profile', 'Your data stays on this profile.')
    facts = ''.join('<div><strong>%d</strong><span>%s</span></div>' % (n[k], label) for k, label in
                    (('logs', 'Activities logged'), ('checkins', 'Check-ins'), ('types', 'Activity types'), ('goals', 'Weekly goals')))
    info = card(c.user['name'], '<div class="facts">%s</div>%s' % (
        facts, '<p class="hint">This is a demo profile with sample data. It is removed automatically after a while.</p>' if c.user['demo'] else ''), 'span-6',
        sub='Demo profile' if c.user['demo'] else 'Signed in')
    export = card('Export your data', '<p>Download your records as CSV files to open in a spreadsheet.</p><div class="btn-row">'
                  '<a class="btn primary" href="/export" download>%s Activities</a><a class="btn ghost" href="/export?kind=checkins" download>%s Check-ins</a></div>' % (icon('download'), icon('download')), 'span-6')
    danger = card('Delete profile', '<p>Permanently removes this profile and every activity, check-in and goal in it. This cannot be undone.</p>' + form(
        'delete-profile', '', c.csrf, 'Delete profile and data', 'danger', 'Permanently delete this profile and all of its data?'), 'span-12 danger-zone')
    return head + '<div class="board">%s%s%s</div>' % (info, export, danger)


# ----------------------------------------------------------------------------- signed-out screen
def auth(csrf, message='', tab='in', next_path=''):
    """Sign-in / create-profile screen with a launch-demo shortcut."""
    pw = lambda name, auto: ('<label class="field"><span>Password</span><span class="pw"><input name="password" type="password" required minlength="8" maxlength="128" autocomplete="%s">'
                             '<button type="button" class="icon-btn" data-toggle-password aria-label="Show password">%s</button></span></label>') % (auto, icon('eye'))
    signin = form('login', field('name', 'Profile name', 'text', '', 'required maxlength="60" autocomplete="username"') + pw('password', 'current-password'), csrf, 'Sign in', cls='stack')
    signup = form('register', field('name', 'Profile name', 'text', '', 'required maxlength="60" autocomplete="username"') + pw('password', 'new-password')
                  + '<p class="hint">Use at least 8 characters. Pick any profile name, no email needed.</p>', csrf, 'Create profile', cls='stack')
    demo = form('demo', '', csrf, 'Launch demo with sample data', 'ghost', cls='demo')
    alert = '<div class="alert" role="alert">%s<span>%s</span></div>' % (icon('info'), esc(message)) if message else ''
    art = ('<aside class="auth-art" aria-hidden="true"><div class="art-card a1"><small>Mood this week</small><div class="faces">%s</div></div>'
           '<div class="art-card a2"><small>Activity streak</small><strong>%s 12 days</strong></div>'
           '<div class="art-card a3"><small>Weekly goal</small><div class="bar"><i style="width:72%%"></i></div><b>108 / 150 min</b></div>'
           '<svg class="hills" viewBox="0 0 600 320" preserveAspectRatio="none"><path d="M0 200 C120 120 220 150 330 190 S520 220 600 150 V320 H0Z" fill="rgba(255,255,255,.16)"/>'
           '<path d="M0 250 C140 180 260 220 360 250 S530 270 600 220 V320 H0Z" fill="rgba(255,255,255,.22)"/>'
           '<path d="M0 290 C160 250 300 285 420 285 S560 290 600 270 V320 H0Z" fill="rgba(255,255,255,.32)"/></svg></aside>') % (
        ''.join(charts.face(i, 34) for i in (3, 4, 2, 5, 4)), icon('flame'))
    return ('<div class="auth"><section class="auth-card">%s<h1>Small habits.<br>Meaningful insights.</h1>'
            '<p class="lead">Track activities, mood and energy, then see what actually helps.</p>%s'
            '<input class="tab-radio" type="radio" name="tab" id="tab-in"%s><input class="tab-radio" type="radio" name="tab" id="tab-up"%s>'
            '<div class="tabs" role="tablist"><label for="tab-in">Sign in</label><label for="tab-up">Create profile</label></div>'
            '<div class="panel panel-in">%s</div><div class="panel panel-up">%s</div>'
            '<div class="or"><span>or explore first</span></div>%s</section>%s</div>') % (
        logo(), alert, ' checked' if tab == 'in' else '', ' checked' if tab == 'up' else '', signin, signup, demo, art)
