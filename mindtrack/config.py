"""Settings read from environment variables, plus time-zone helpers.

Everything has a safe default so `python app.py` works with no setup.
"""
import os
import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

try:  # zoneinfo ships with Python 3.9+, but Windows also needs the `tzdata` package
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

ROOT = Path(__file__).resolve().parent.parent

# Where the SQLite file lives. On a cloud host, point this at a persistent disk.
DB_PATH = os.environ.get('DATABASE_PATH', str(ROOT / 'mindtrack.db'))
# Adds the `Secure` flag to cookies. Turn on whenever the site is served over HTTPS.
HTTPS_ONLY = os.environ.get('HTTPS_ONLY') == '1'
# Time zone used until the browser tells us its own (see static/app.js).
DEFAULT_TZ = os.environ.get('APP_TIMEZONE', 'America/Chicago')
# Anonymous demo profiles beyond this many are pruned (oldest first).
DEMO_PROFILE_LIMIT = int(os.environ.get('DEMO_PROFILE_LIMIT', '150'))
# Sessions last this long.
SESSION_SECONDS = 30 * 24 * 3600
# Optional: write-ahead logging. Leave off on network file systems (e.g. PythonAnywhere).
SQLITE_WAL = os.environ.get('SQLITE_WAL') == '1'


def _load_secret():
    """Signing key for session cookies.

    Use SECRET_KEY when provided. Otherwise generate one and keep it next to the
    database so sessions survive restarts without any configuration.
    """
    configured = os.environ.get('SECRET_KEY')
    if configured:
        return configured
    key_file = Path(DB_PATH).with_suffix('.secret')
    try:
        if key_file.exists():
            return key_file.read_text().strip()
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        key_file.write_text(key)
        return key
    except OSError:  # read-only disk: fall back to a per-process key
        return secrets.token_hex(32)


SECRET = _load_secret()

_TZ_NAME = re.compile(r'^[A-Za-z0-9_+\-/]{1,40}$')


def now(tz_name=None):
    """Current local time in the viewer's time zone (falls back to the server default, then the system clock)."""
    for name in (tz_name, DEFAULT_TZ):
        if name and ZoneInfo and _TZ_NAME.match(name):
            try:
                return datetime.now(ZoneInfo(name))
            except Exception:  # unknown zone name or missing tzdata
                continue
    return datetime.now()


def today(tz_name=None):
    """Today's date in the viewer's time zone."""
    return now(tz_name).date()


def monday(day):
    """The Monday of the week containing `day` (weeks run Monday to Sunday)."""
    return day - timedelta(days=day.weekday())
