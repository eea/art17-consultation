# -*- coding: utf-8 -*-

from smart_getenv import getenv

# Turn this off on production
DEBUG = getenv("DEBUG", type=bool, default=False)

# This is mandatory. Please define a secret key - random sequence of characters
SECRET_KEY = getenv("SECRET_KEY", default="")

SQLALCHEMY_DATABASE_URI = "{schema}://{user}:{pwd}@{host}/{dbname}".format(
    schema=getenv("DB_SCHEMA", default="sqlite"),
    user=getenv("DB_USER", default=""),
    pwd=getenv("DB_PASS", default=""),
    host=getenv("DB_HOST", default=""),
    dbname=getenv("DB_NAME", default=""),
)

SQLALCHEMY_BINDS = {
    "factsheet": "{schema}://{user}:{pwd}@{host}/{bindname}".format(
        schema=getenv("DB_SCHEMA", default="sqlite"),
        user=getenv("DB_USER", default=""),
        pwd=getenv("DB_PASS", default=""),
        host=getenv("DB_HOST", default=""),
        bindname=getenv("BIND_NAME", default=""),
    )
}
SQLALCHEMY_TRACK_MODIFICATIONS = False

ASSETS_DEBUG = getenv("ASSETS_DEBUG", type=bool, default=False)
# The JS bundle is built with the image (flask assets build) and the code is
# read-only: no rebuild or cache at runtime. Set ASSETS_AUTO_BUILD=True when
# developing with ASSETS_DEBUG=False.
ASSETS_AUTO_BUILD = getenv("ASSETS_AUTO_BUILD", type=bool, default=False)
ASSETS_CACHE = ASSETS_AUTO_BUILD
ASSETS_MANIFEST = False
ADMIN_INTERFACE = getenv("ADMIN_INTERFACE", type=bool, default=True)
# EU assessment mode lets anybody (even anonymous visitors) add and change
# assessments. Off; change it here only for a closed EU assessment instance.
EU_ASSESSMENT_MODE = False
# Log file of the "art17.auth" logger (logins, LDAP errors); empty = stderr
AUTH_LOG_FILE = getenv("AUTH_LOG_FILE", default="")
# Admin > Upload (files for the import commands): off, it writes files on the
# server. Turn it on only while importing data, the files go to UPLOAD_FOLDER.
ADMIN_UPLOADS_ENABLED = getenv("ADMIN_UPLOADS_ENABLED", type=bool, default=False)
UPLOAD_FOLDER = getenv("UPLOAD_FOLDER", default="/tmp/uploads")

EEA_LDAP_PROTOCOL = getenv("EEA_LDAP_PROTOCOL", default="")
EEA_LDAP_SERVER = getenv("EEA_LDAP_SERVER", default="")
EEA_LDAP_PORT = getenv("EEA_LDAP_PORT", default="")
# Seconds to wait for the LDAP server before giving up on a login attempt
EEA_LDAP_TIMEOUT = getenv("EEA_LDAP_TIMEOUT", type=int, default=10)

# Max login attempts per client IP, e.g. "10 per minute;50 per hour"
LOGIN_RATE_LIMIT = getenv("LOGIN_RATE_LIMIT", default="10 per minute;50 per hour")
# Max registration / forgot-password submissions per client IP
ACCOUNT_RATE_LIMIT = getenv("ACCOUNT_RATE_LIMIT", default="5 per minute;20 per hour")
# Number of reverse proxies in front of the app that set X-Forwarded-For
# (e.g. 1 for the Rancher ingress). 0 = trust no proxy headers.
PROXY_FIX_X_FOR = getenv("PROXY_FIX_X_FOR", type=int, default=0)
# Proxies that set X-Forwarded-Proto (the ingress terminates HTTPS): links in
# emails (password reset) and secure cookies then use https. Same as above.
PROXY_FIX_X_PROTO = getenv("PROXY_FIX_X_PROTO", type=int, default=PROXY_FIX_X_FOR)
PREFERRED_URL_SCHEME = getenv("PREFERRED_URL_SCHEME", default="https")

# Cookies: HTTPS only outside development, not sent by other sites' requests
SESSION_COOKIE_SECURE = getenv("SESSION_COOKIE_SECURE", type=bool, default=not DEBUG)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
REMEMBER_COOKIE_HTTPONLY = True
REMEMBER_COOKIE_SAMESITE = "Lax"
# A login lasts this many hours without activity
SESSION_LIFETIME_HOURS = getenv("SESSION_LIFETIME_HOURS", type=int, default=12)
# Strict-Transport-Security on HTTPS responses (0 = not sent, ex: when the
# ingress sends it)
HSTS_SECONDS = getenv("HSTS_SECONDS", type=int, default=0)
# Largest request body (uploads, forms), in MB
MAX_CONTENT_LENGTH = getenv("MAX_CONTENT_LENGTH_MB", type=int, default=20) * 1024 * 1024
# Only for the token links Flask-Security signs, not for passwords
SECURITY_PASSWORD_SALT = getenv("SECURITY_PASSWORD_SALT", default="salted")

# Set this for correct links in emails.
if getenv("ART17_SERVER_NAME", default=None) is not None:
    ART17_SERVER_NAME = getenv("ART17_SERVER_NAME")
    SECURITY_EMAIL_SENDER = DEFAULT_MAIL_SENDER = "noreply@" + ART17_SERVER_NAME
elif getenv("SERVER_NAME", default=None) is not None:
    SERVER_NAME = getenv("SERVER_NAME")
    SECURITY_EMAIL_SENDER = DEFAULT_MAIL_SENDER = "noreply@" + SERVER_NAME

SECURITY_POST_REGISTER_VIEW = getenv(
    "SECURITY_POST_REGISTER_VIEW", default="/article17/"
)

SENTRY_DSN = getenv("SENTRY_DSN", default="")

# Destination for PDF reports in the Factsheet module
PDF_DESTINATION = getenv("PDF_DESTINATION", default="./instance/pdf")
PDF_URL_PREFIX = getenv("PDF_URL_PREFIX", default="http://localhost:5000")

MAPS_STATIC = getenv("MAPS_STATIC", default="maps/")

DEMO_SERVER = getenv("DEMO_SERVER", type=bool, default=True)

SCRIPT_NAME = getenv("SCRIPT_NAME", default="/article17")

FACTSHEETS_REMOTE_URL = getenv("FACTSHEETS_REMOTE_URL", default="")

EEA_PASSWORD_RESET = getenv("EEA_PASSWORD_RESET", default="")

# MAIL SERVER
MAIL_SERVER = getenv("MAIL_SERVER")
MAIL_PORT = int(getenv("MAIL_PORT") or 25)
MAIL_USE_TLS = getenv("MAIL_USE_TLS", type=bool, default=False)
MAIL_USE_SSL = getenv("MAIL_USE_SSL", type=bool, default=False)
MAIL_USERNAME = getenv("MAIL_USERNAME")
MAIL_PASSWORD = getenv("MAIL_PASSWORD")

SECURITY_CONFIRMABLE = False
SECURITY_SEND_REGISTER_EMAIL = False

# SENTRY

SENTRY_DSN = getenv("SENTRY_DSN", default="")
SENTRY_ENVIRONMENT = getenv("SENTRY_ENVIRONMENT", default="production")
