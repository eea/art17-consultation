from flask import current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# In-memory storage: limits are per app process. Enough to slow down
# password guessing and email flooding; behind a proxy set PROXY_FIX_X_FOR so
# the client IP (not the proxy's) is used as the key.
limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")


def login_rate_limit():
    return current_app.config.get("LOGIN_RATE_LIMIT", "10 per minute;50 per hour")


def account_rate_limit():
    """Registration and forgot-password (both can send emails)."""
    return current_app.config.get("ACCOUNT_RATE_LIMIT", "5 per minute;20 per hour")
