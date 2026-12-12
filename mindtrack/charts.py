"""Server-rendered SVG/HTML charts. No JavaScript or third-party libraries are needed.

Colours come from CSS variables (see static/style.css) so charts follow light/dark mode.
"""
import calendar
import math
from datetime import date

from .ui import esc

# One colour per activity category id (matches the seeded activity_category rows).
CATEGORY_COLORS = {1: '#10b981', 2: '#6366f1', 3: '#f59e0b', 4: '#8b5cf6', 5: '#3b82f6', 6: '#ec4899'}
MOOD_WORDS = ['Rough', 'Low', 'Okay', 'Good', 'Great']
ENERGY_WORDS = ['Drained', 'Low', 'Steady', 'Good', 'Charged']
DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def category_color(category_id):
    return CATEGORY_COLORS.get(category_id, '#64748b')


def short_date(iso_date):
    """'2026-12-03' -> 'Dec 3'."""
    d = date.fromisoformat(iso_date)
    return '%s %d' % (d.strftime('%b'), d.day)


def face(level, size=44, decorative=True):
    """A small mood face for ratings 1 (rough) to 5 (great)."""
    background = ['#fca5a5', '#fdba74', '#fde68a', '#bef264', '#6ee7b7'][level - 1]
    mouth = {1: 'M8.2 17.4 Q12 12.8 15.8 17.4', 2: 'M8.6 16.6 Q12 14.2 15.4 16.6', 3: 'M9 15.6 H15',
             4: 'M8.4 14.2 Q12 18 15.6 14.2', 5: 'M7.6 13.4 Q12 20.4 16.4 13.4 Z'}[level]
    fill = '#1f2d2f' if level == 5 else 'none'
    aria = 'aria-hidden="true"' if decorative else 'role="img" aria-label="Mood %d of 5"' % level
    return ('<svg class="face" width="%d" height="%d" viewBox="0 0 24 24" %s>'
            '<circle cx="12" cy="12" r="11" fill="%s"/>'
            '<circle cx="8.6" cy="9.6" r="1.2" fill="#1f2d2f"/><circle cx="15.4" cy="9.6" r="1.2" fill="#1f2d2f"/>'
            '<path d="%s" fill="%s" stroke="#1f2d2f" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>') % (size, size, aria, background, mouth, fill)


def _smooth(points, lo, hi):
    """Catmull-Rom spline through the points, as an SVG path with clamped control points."""
    clamp = lambda y: max(lo, min(hi, y))
    path = 'M%.1f,%.1f' % points[0]
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]
        p1, p2 = points[i], points[i + 1]
        p3 = points[min(i + 2, len(points) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, clamp(p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, clamp(p2[1] - (p3[1] - p1[1]) / 6))
        path += ' C%.1f,%.1f %.1f,%.1f %.1f,%.1f' % (c1 + c2 + p2)
    return path


def trend_chart(rows):
    """Mood and energy (1-5) over the latest check-ins; `rows` are oldest-first."""
    if not rows:
        return ''
    left, right, top, bottom = 34, 622, 24, 204
    y = lambda v: bottom - (v - 1) * (bottom - top) / 4
    x = lambda i: left + (i * (right - left) / (len(rows) - 1) if len(rows) > 1 else (right - left) / 2)
    out = ['<svg class="trend" viewBox="0 0 640 244" role="img" aria-label="Mood and energy ratings, latest %d check-ins">' % len(rows),
           '<defs>'
           '<linearGradient id="g-mood" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--c-mood);stop-opacity:.30"/><stop offset="1" style="stop-color:var(--c-mood);stop-opacity:0"/></linearGradient>'
           '<linearGradient id="g-energy" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--c-energy);stop-opacity:.22"/><stop offset="1" style="stop-color:var(--c-energy);stop-opacity:0"/></linearGradient>'
           '</defs>']
    for v in range(1, 6):
        out.append('<line class="grid" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/><text class="axis" x="%d" y="%.1f" text-anchor="end">%d</text>'
                   % (left, right, y(v), y(v), left - 10, y(v) + 4, v))
    for key, cls in (('energy_rating', 'energy'), ('mood_rating', 'mood')):
        pts = [(x(i), y(r[key])) for i, r in enumerate(rows)]
        if len(pts) > 1:
            line = _smooth(pts, top, bottom)
            out.append('<path d="%s L%.1f,%d L%.1f,%d Z" fill="url(#g-%s)"/>' % (line, pts[-1][0], bottom, pts[0][0], bottom, cls))
            out.append('<path class="line %s" d="%s"/>' % (cls, line))
        for i, r in enumerate(rows):
            out.append('<circle class="pt %s" cx="%.1f" cy="%.1f" r="4"><title>%s, %s %d/5</title></circle>'
                       % (cls, pts[i][0], pts[i][1], esc(short_date(r['check_in_date'])), cls.title(), r[key]))
    for i in sorted({0, len(rows) // 2, len(rows) - 1}):
        out.append('<text class="axis" x="%.1f" y="232" text-anchor="middle">%s</text>' % (x(i), esc(short_date(rows[i]['check_in_date']))))
    return ''.join(out) + '</svg>'


def donut(parts, center_big, center_small, size=176, thickness=22):
    """Ring split into coloured arcs. `parts` is [(label, value, colour), ...]."""
    r = (size - thickness) / 2
    c = 2 * math.pi * r
    mid = size / 2
    total = sum(v for _l, v, _c in parts)
    out = ['<svg class="donut" viewBox="0 0 %d %d" role="img" aria-label="%s">' % (size, size, esc(center_big + ' ' + center_small)),
           '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" class="donut-track" stroke-width="%d"/>' % (mid, mid, r, thickness)]
    offset = 0.0
    for label, value, colour in parts:
        if total <= 0:
            break
        length = c * value / total
        out.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-width="%d" stroke-dasharray="%.2f %.2f" '
                   'stroke-dashoffset="%.2f" transform="rotate(-90 %.1f %.1f)"><title>%s: %d min</title></circle>'
                   % (mid, mid, r, colour, thickness, max(length - 3, 0.5), c, -offset, mid, mid, esc(label), value))
        offset += length
    out.append('<text class="donut-big" x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % (mid, mid + 4, esc(center_big)))
    out.append('<text class="donut-small" x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % (mid, mid + 24, esc(center_small)))
    return ''.join(out) + '</svg>'


def ring(percent, size=72, stroke=8, colour='var(--accent)'):
    """Circular progress indicator with the percentage in the middle."""
    r = (size - stroke) / 2
    c = 2 * math.pi * r
    shown = max(0, min(percent, 100))
    return ('<svg class="ring" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%d%% complete">'
            '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" class="donut-track" stroke-width="%d"/>'
            '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-width="%d" stroke-linecap="round" '
            'stroke-dasharray="%.2f %.2f" transform="rotate(-90 %.1f %.1f)"/>'
            '<text x="%.1f" y="%.1f" text-anchor="middle" class="ring-text">%d%%</text></svg>'
            ) % (size, size, size, size, percent, size / 2, size / 2, r, stroke, size / 2, size / 2, r, colour, stroke,
                 c * shown / 100, c, size / 2, size / 2, size / 2, size / 2 + 4, percent)


def week_bars(values, today_index):
    """Seven vertical bars (Monday to Sunday) with minutes underneath."""
    peak = max(max(values), 60)
    out = ['<svg class="bars" viewBox="0 0 336 206" role="img" aria-label="Minutes logged each day this week">']
    for i, v in enumerate(values):
        x = 10 + i * 46
        fill_h = max(10, 140 * v / peak) if v else 0
        out.append('<rect class="bar-track" x="%d" y="14" width="28" height="140" rx="14"/>' % x)
        if v:
            out.append('<rect class="bar-fill%s" x="%d" y="%.1f" width="28" height="%.1f" rx="14"><title>%s: %d min</title></rect>'
                       % (' today' if i == today_index else '', x, 154 - fill_h, fill_h, DAY_NAMES[i], v))
        out.append('<text class="axis%s" x="%d" y="176" text-anchor="middle">%s</text>' % (' strong' if i == today_index else '', x + 14, DAY_NAMES[i]))
        out.append('<text class="axis dim" x="%d" y="194" text-anchor="middle">%s</text>' % (x + 14, ('%dm' % v) if v else '-'))
    return ''.join(out) + '</svg>'


def heatmap(grid):
    """Weekday (rows) by two-hour block (columns) activity heat map."""
    peak = max((v for row in grid for v in row), default=0) or 1
    out = ['<svg class="heat" viewBox="0 0 620 262" role="img" aria-label="When you are most active, by weekday and time of day">']
    for r, row in enumerate(grid):
        out.append('<text class="axis" x="30" y="%d" text-anchor="end">%s</text>' % (r * 32 + 22, DAY_NAMES[r]))
        for c, v in enumerate(row):
            x, y = 40 + c * 48, r * 32 + 4
            out.append('<rect class="heat-cell" x="%d" y="%d" width="44" height="28" rx="7"/>' % (x, y))
            if v:
                out.append('<rect class="heat-on" x="%d" y="%d" width="44" height="28" rx="7" fill-opacity="%.2f"><title>%s %02d:00-%02d:00: %d min</title></rect>'
                           % (x, y, 0.18 + 0.82 * v / peak, DAY_NAMES[r], c * 2, c * 2 + 2, v))
    for c in range(12):
        out.append('<text class="axis dim" x="%d" y="252" text-anchor="middle">%02d</text>' % (62 + c * 48, c * 2))
    return ''.join(out) + '</svg>'


def month_calendar(today, active):
    """Month grid (Monday first); days with logged activity get a dot."""
    rows = ['<div class="cal-head">%s</div>' % ''.join('<span>%s</span>' % n[0] for n in DAY_NAMES), '<div class="cal-grid">']
    for week in calendar.Calendar(0).monthdayscalendar(today.year, today.month):
        for day in week:
            if not day:
                rows.append('<span class="cal-day blank"></span>')
                continue
            key = date(today.year, today.month, day).isoformat()
            cls = 'cal-day' + (' on' if key in active else '') + (' today' if day == today.day else '')
            rows.append('<span class="%s" title="%s">%d</span>' % (cls, 'Active' if key in active else '', day))
    return ''.join(rows) + '</div>'
