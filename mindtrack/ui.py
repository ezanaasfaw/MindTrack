"""HTML building blocks: escaping, icons, form helpers and the page shell.

Every piece of user-supplied text must pass through esc() before it is placed in HTML.
"""
import html

# 24x24 line icons (stroke style), drawn inline so no icon font or image requests are needed.
ICONS = {
    'grid': '<rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/>',
    'pulse': '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    'target': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    'trend': '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
    'download': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    'logout': '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    'moon': '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    'flame': '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1.1-2.1-.2-4 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    'heart': '<path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7z"/>',
    'zap': '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    'clock': '<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>',
    'plus': '<path d="M12 5v14M5 12h14"/>',
    'trash': '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
    'chevron': '<polyline points="6 9 12 15 18 9"/>',
    'user': '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    'bulb': '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.3h6c0-1 .4-1.8 1-2.3A7 7 0 0 0 12 2z"/>',
    'calendar': '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    'eye': '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    'check': '<polyline points="20 6 9 17 4 12"/>',
    'search': '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
}

# (url, label, icon, css class)
NAV = [('/', 'Overview', 'grid', ''), ('/activities', 'Activities', 'pulse', ''),
       ('/goals', 'Goals', 'target', ''), ('/insights', 'Insights', 'trend', ''),
       ('/export', 'Export CSV', 'download', 'desktop-only'), ('/profile', 'Profile', 'user', 'mobile-only')]


def esc(value):
    return html.escape('' if value is None else str(value), quote=True)


def icon(name, cls=''):
    return ('<svg class="ic %s" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>') % (cls, ICONS[name])


# ----------------------------------------------------------------------------- form helpers
def options(rows, key, label, selected=None):
    return ''.join('<option value="%s"%s>%s</option>' % (esc(r[key]), ' selected' if str(r[key]) == str(selected) else '', esc(r[label]))
                   for r in rows)


def field(name, label, typ='text', value='', extra=''):
    return '<label class="field"><span>%s</span><input name="%s" type="%s" value="%s" %s></label>' % (
        esc(label), esc(name), typ, esc(value), extra)


def select(name, label, opts, extra=''):
    return '<label class="field"><span>%s</span><select name="%s" %s>%s</select></label>' % (esc(label), esc(name), extra, opts)


def hidden(name, value):
    return '<input type="hidden" name="%s" value="%s">' % (esc(name), esc(value))


def form(action, body, csrf, button='Save', kind='primary', confirm='', cls=''):
    """A POST form with its CSRF token. `kind`: primary, ghost or danger. `confirm` asks before submitting."""
    return ('<form method="post" action="/%s" class="%s"%s>%s%s<button class="btn %s">%s</button></form>'
            % (action, cls, ' data-confirm="%s"' % esc(confirm) if confirm else '', hidden('csrf', csrf), body, kind, button))


def chip(text, colour='#64748b'):
    return '<span class="chip" style="--chip:%s">%s</span>' % (colour, esc(text))


def card(title, body, cls='', action='', sub=''):
    """A titled panel. `action` is small HTML (a link or toggle) shown on the right of the title."""
    head = ''
    if title:
        head = '<div class="card-head"><div><h2>%s</h2>%s</div>%s</div>' % (esc(title), '<p class="sub">%s</p>' % esc(sub) if sub else '', action)
    return '<section class="card %s">%s%s</section>' % (cls, head, body)


def page_head(title, sub='', actions=''):
    # '<!--tools-->' is replaced by layout() with the theme toggle and profile shortcut.
    return ('<div class="page-head"><div><h1>%s</h1>%s</div><div class="head-tools">%s<!--tools--></div></div>'
            % (esc(title), '<p class="lead">%s</p>' % esc(sub) if sub else '', actions))


# ----------------------------------------------------------------------------- page shell
def _head(title):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#0d2b30">'
            '<title>%s</title><link rel="icon" href="/favicon.svg" type="image/svg+xml">'
            '<link rel="preload" href="/fonts/plus-jakarta-sans-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>'
            '<link rel="stylesheet" href="/style.css"><script src="/app.js"></script></head>') % esc(title)


def logo(size=''):
    return '<a class="brand %s" href="/"><span class="logo">M</span><span class="brand-text">MindTrack<small>Personal analytics</small></span></a>' % size


def theme_button():
    return ('<button type="button" class="icon-btn" data-theme-toggle aria-label="Switch between light and dark mode">'
            '<span class="when-light">%s</span><span class="when-dark">%s</span></button>') % (icon('moon'), icon('sun'))


def layout(body, user=None, title='MindTrack', path='/', csrf='', flash=''):
    """Wrap page content. `user` is {'name': ..., 'demo': bool} for signed-in pages, None for guests."""
    toast = '<div class="toast" role="status">%s</div>' % esc(flash) if flash else ''
    if not user:
        return _head(title + ' · MindTrack') + '<body class="guest">' + toast + body + '</body></html>'
    nav = ''.join('<a href="%s" class="%s"%s%s>%s<span>%s</span></a>' % (
        url, cls, ' aria-current="page"' if path == url else '', ' download' if url == '/export' else '', icon(ic), label)
        for url, label, ic, cls in NAV)
    initial = esc((user['name'][:1] or '?').upper())
    sidebar = ('<aside class="sidebar">%s<nav aria-label="Main">%s</nav><div class="side-foot">'
               '<a class="me" href="/profile"><span class="avatar">%s</span><span><strong>%s</strong><small>%s</small></span></a>'
               '<form method="post" action="/logout">%s<button class="icon-btn" aria-label="Sign out" title="Sign out">%s</button></form></div></aside>'
               % (logo(), nav, initial, esc(user['name']), 'Demo · sample data' if user['demo'] else 'Signed in', hidden('csrf', csrf), icon('logout')))
    tools = theme_button() + '<a class="avatar link" href="/profile" aria-label="Profile">%s</a>' % initial
    main = '<main>%s<footer>MindTrack · Personal analytics, not medical advice.</footer></main>' % body.replace('<!--tools-->', tools)
    return _head(title + ' · MindTrack') + '<body class="workspace">' + toast + sidebar + main + '</body></html>'
