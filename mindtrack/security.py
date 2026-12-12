"""Password hashing, signed session tokens and a small login throttle."""
import hashlib
import hmac
import secrets
import threading
import time as _time
from collections import defaultdict, deque

from .config import SECRET, SESSION_SECONDS

PBKDF2_ROUNDS = 600_000
# Stored instead of a hash for anonymous demo profiles: it can never match a password.
NO_PASSWORD = '!'


def hash_password(password, salt=None):
    """Return 'salt:hash' using PBKDF2-HMAC-SHA256 (salted and deliberately slow)."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), PBKDF2_ROUNDS)
    return salt + ':' + digest.hex()


def verify_password(stored, password):
    if ':' not in stored:  # demo profiles have no password
        return False
    salt = stored.split(':', 1)[0]
    return hmac.compare_digest(stored, hash_password(password, salt))


def _sign(raw):
    return hmac.new(SECRET.encode(), raw.encode(), 'sha256').hexdigest()


def make_token(user_id):
    """Session cookie value: 'user_id:nonce:expiry:signature'. The nonce doubles as the CSRF token."""
    raw = '%d:%s:%d' % (user_id, secrets.token_hex(16), int(_time.time()) + SESSION_SECONDS)
    return raw + ':' + _sign(raw)


def read_token(token):
    """Return (user_id, csrf_token) for a valid, unexpired token, otherwise None."""
    try:
        raw, signature = token.rsplit(':', 1)
        uid, nonce, expiry = raw.split(':')
        if hmac.compare_digest(signature, _sign(raw)) and int(expiry) > _time.time():
            return int(uid), nonce
    except (ValueError, AttributeError):
        pass
    return None


class Throttle:
    """Allow at most `limit` failed logins per client within `window` seconds (in memory)."""

    def __init__(self, limit=8, window=300):
        self.limit, self.window = limit, window
        self.failures = defaultdict(deque)
        self.lock = threading.Lock()

    def _recent(self, key):
        queue, now = self.failures[key], _time.time()
        while queue and now - queue[0] > self.window:
            queue.popleft()
        return queue

    def blocked(self, key):
        with self.lock:
            return len(self._recent(key)) >= self.limit

    def record_failure(self, key):
        with self.lock:
            self._recent(key).append(_time.time())

    def reset(self, key):
        with self.lock:
            self.failures.pop(key, None)
