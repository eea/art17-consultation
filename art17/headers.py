"""Security headers on every response: Content-Security-Policy (with a
per-request nonce for the inline scripts), clickjacking and MIME sniffing
protection, HSTS."""

import secrets
from urllib.parse import urlsplit

import flask

# Third-party scripts/styles loaded by the templates (select2, with SRI)
CDN = "https://cdn.jsdelivr.net"

# The app uses none of these browser features
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
    "microphone=(), payment=(), usb=()"
)


def csp_nonce():
    """The nonce of the current request, for <script nonce="...">."""
    if "csp_nonce" not in flask.g:
        flask.g.csp_nonce = secrets.token_urlsafe(16)
    return flask.g.csp_nonce


def allow_inline_scripts():
    """Called by templates that load CKEditor 4: its toolbar uses inline event
    handlers. The page then allows inline scripts (still no other hosts)."""
    flask.g.csp_allow_inline = True
    return ""


def inline_scripts_allowed():
    # Flask-Admin's templates have inline scripts and event handlers
    return flask.g.get("csp_allow_inline") or flask.request.path.startswith("/admin/")


def sentry_csp_report_uri(dsn):
    """The Sentry security (CSP report) endpoint of a DSN, or None."""
    try:
        parts = urlsplit(dsn)
        project_id = parts.path.strip("/").split("/")[-1]
        if not (parts.scheme and parts.hostname and parts.username and project_id):
            return None
        port = f":{parts.port}" if parts.port else ""
        return (
            f"{parts.scheme}://{parts.hostname}{port}/api/{project_id}/security/"
            f"?sentry_key={parts.username}"
        )
    except ValueError:
        return None


def content_security_policy(app):
    if inline_scripts_allowed():
        # no nonce: with a nonce, browsers ignore 'unsafe-inline'
        scripts = f"script-src 'self' 'unsafe-inline' {CDN}"
    else:
        scripts = f"script-src 'self' 'nonce-{csp_nonce()}' {CDN}"
    policy = [
        "default-src 'self'",
        scripts,
        # CKEditor, select2 and jQuery set inline styles
        f"style-src 'self' 'unsafe-inline' {CDN}",
        # maps and factsheet images can come from other EEA servers
        "img-src 'self' data: https:",
        # fonts.css loads Roboto Condensed from Google Fonts
        "font-src 'self' data: https://fonts.gstatic.com",
        "connect-src 'self'",
        # the comments popup is an iframe of the app itself
        "frame-src 'self'",
        "frame-ancestors 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
    report_uri = app.config.get("CSP_REPORT_URI")
    if report_uri is None and app.config.get("SENTRY_DSN"):
        report_uri = sentry_csp_report_uri(app.config["SENTRY_DSN"])
    if report_uri:
        policy.append(f"report-uri {report_uri}")
    return "; ".join(policy)


def reject_nul_bytes():
    """A NUL character in the query string or a form makes the database
    driver fail (500): answer 400 instead."""
    values = [flask.request.path]
    for multidict in (flask.request.args, flask.request.form):
        for key, items in multidict.lists():
            values.append(key)
            values.extend(items)
    if any("\x00" in value for value in values):
        flask.abort(400)


def init_app(app):
    app.add_template_global(csp_nonce)
    app.add_template_global(allow_inline_scripts)
    app.before_request(reject_nul_bytes)

    @app.after_request
    def set_security_headers(response):
        headers = response.headers
        headers.setdefault("Content-Security-Policy", content_security_policy(app))
        headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("Referrer-Policy", "same-origin")
        headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        if response.mimetype == "text/html":
            # pages can show user data: never stored by browsers or proxies
            headers.setdefault("Cache-Control", "no-store")
        if app.config.get("HSTS_SECONDS") and flask.request.is_secure:
            headers.setdefault(
                "Strict-Transport-Security", f"max-age={app.config['HSTS_SECONDS']}"
            )
        return response
