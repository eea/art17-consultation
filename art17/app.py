import logging
import logging.handlers
import sys
from datetime import timedelta

import sentry_sdk
from sentry_sdk.scrubber import DEFAULT_DENYLIST, EventScrubber

import flask
from flask_mail import Mail
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from art17.admin import admin_register
from art17.assets import assets_env
from art17.auth import auth, login_manager
from art17.auth.forms import LoginForm
from art17.auth.script import role_manager, user_manager
from art17.comments import comments
from art17.common import common
from art17.dataset import dataset_manager
from art17 import headers
from art17.factsheet import factsheet, factsheet_manager
from art17.health import HealthCheckMiddleware
from art17.layout import layout
from art17.limiter import limiter
from art17.management.check_new_factsheets_urls import check_new_factsheets_urls
from art17.management.dumpdata import dumpdata
from art17.management.fix_manual import fix_manual
from art17.management.generate_new_factsheets_urls import generate_new_factsheets_urls
from art17.management.generate_new_period import generate_new_period
from art17.management.import_greece import import_greece
from art17.management.import_new_data import import_new_data
from art17.management.loaddata import loaddata
from art17.management.pre_fill_wiki_changes_habitat import pre_fill_wiki_changes_habitat
from art17.management.pre_fill_wiki_changes_species import pre_fill_wiki_changes_species
from art17.management.set_new_factsheets_urls import set_new_factsheets_urls
from art17.maps import maps
from art17.models import db
from art17.progress import progress
from art17.report import report
from art17.summary import summary
from art17.utils import inject_static_file
from art17.wiki import wiki

csrf = CSRFProtect()

DEFAULT_CONFIG = {
    # The proxy sends "Referrer-Policy: no-referrer", so browsers never send the
    # Referer header that Flask-WTF checks on HTTPS; the CSRF token is still checked.
    "WTF_CSRF_SSL_STRICT": False,
    "MAP_SERVICE_SPECIES": "https://nature-art17.eionet.europa.eu/article17/"
    "speciessummary/details/art17ws",
    "MAP_SERVICE_HABITATS": "https://nature-art17.eionet.europa.eu/article17/"
    "habitatsummary/details/art17ws",
    "PDF_DESTINATION": "factsheets",
    "PDF_URL_PREFIX": "",
    "FACTSHEET_DEFAULT_PERIOD": "1",
    "MAPS_STATIC": "",
    "MAPS_FORMAT": "map0{which}{type}/{code}_0{which}_{type}.png",
}


def configure_auth_log_hander(log_path=None):
    """Logins, LDAP errors etc. of the "art17.auth" logger: to AUTH_LOG_FILE
    when it is set, else to stderr (the container log)."""
    auth_logger = logging.getLogger("art17.auth")
    for handler in list(auth_logger.handlers):
        auth_logger.removeHandler(handler)
    handler = None
    if log_path:
        try:
            handler = logging.handlers.RotatingFileHandler(
                log_path,
                maxBytes=1024 * 1024,  # 1 MB
                backupCount=4,
            )
        except OSError as e:
            print(f"WARNING: cannot open AUTH_LOG_FILE {log_path}: {e}", file=sys.stderr)
    if handler is None:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            "[%(asctime)s] %(name)s %(levelname)s %(message)s",
        )
    )
    handler.setLevel(logging.INFO)
    auth_logger.addHandler(handler)
    auth_logger.setLevel(logging.INFO)
    auth_logger.propagate = False


def create_app(config={}, testing=False):
    app = flask.Flask(__name__, instance_relative_config=True)
    app.config.update(DEFAULT_CONFIG)
    if testing:
        app.testing = True
        app.config.from_pyfile("test_settings.py", silent=True)
    else:
        app.config.from_pyfile("settings.py")
    app.config.update(config)
    if not app.testing:
        check_secret_key(app)
    create_cli_commands(app)
    csrf.init_app(app)
    headers.init_app(app)
    app.permanent_session_lifetime = timedelta(
        hours=app.config.get("SESSION_LIFETIME_HOURS", 12)
    )
    # the session cookie expires after SESSION_LIFETIME_HOURS without activity
    app.before_request(make_session_permanent)
    limiter.init_app(app)
    app.register_error_handler(429, rate_limited)
    assets_env.init_app(app)
    migrate = Migrate()
    db.init_app(app)
    migrate.init_app(app, db)
    if app.config.get("ADMIN_INTERFACE", True):
        admin_register(app)
    app.register_blueprint(layout)
    app.register_blueprint(summary)
    app.register_blueprint(report)
    app.register_blueprint(progress)
    if not app.testing:
        app.register_blueprint(auth)
    app.register_blueprint(comments)
    app.register_blueprint(common)
    app.register_blueprint(wiki)
    app.register_blueprint(maps)
    app.register_blueprint(factsheet)
    login_manager.init_app(app)
    login_manager.login_view = "login"
    Mail().init_app(app)
    app.add_template_global(inject_static_file)
    if app.config.get("SENTRY_DSN"):
        sentry_sdk.init(
            dsn=app.config.get("SENTRY_DSN"),
            # no cookies, IP addresses or user details; the form fields with
            # passwords are scrubbed (the default list misses new_password...)
            send_default_pii=False,
            event_scrubber=EventScrubber(
                denylist=DEFAULT_DENYLIST + SENTRY_EXTRA_DENYLIST, recursive=True
            ),
            environment=app.config.get("SENTRY_ENVIRONMENT", "production"),
        )
    proxy_for = app.config.get("PROXY_FIX_X_FOR", 0)
    proxy_proto = app.config.get("PROXY_FIX_X_PROTO", 0)
    if proxy_for or proxy_proto:
        # The real client IP (rate limits) and scheme (https links in emails,
        # secure cookies) from the ingress' X-Forwarded-For/-Proto headers
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_for, x_proto=proxy_proto)

    url_prefix = app.config.get("URL_PREFIX")
    if url_prefix:
        app.wsgi_app = create_url_prefix_middleware(app.wsgi_app, url_prefix)

    # outermost: answers before the proxy/prefix handling and the app
    app.wsgi_app = HealthCheckMiddleware(app.wsgi_app)

    if not app.testing:
        configure_auth_log_hander(app.config.get("AUTH_LOG_FILE"))

    return app


# placeholders found in example settings files, never valid keys
WEAK_SECRET_KEYS = {"", "secret", "my-secret-key", "changeme", "change-me"}
SENTRY_EXTRA_DENYLIST = [
    "new_password",
    "new_password_confirm",
    "password_confirm",
    "csrf_token",
]


def check_secret_key(app):
    """The secret key signs the session cookies and the password reset links."""
    key = app.config.get("SECRET_KEY") or ""
    if key in WEAK_SECRET_KEYS and not app.debug:
        raise RuntimeError("SECRET_KEY is not set (or is an example value)")
    if len(key) < 32 and not app.debug:
        print(
            "WARNING: SECRET_KEY is shorter than 32 characters",
            file=sys.stderr,
        )


def make_session_permanent():
    flask.session.permanent = True


def rate_limited(error):
    if flask.request.endpoint == "auth.login":
        flask.flash(
            "Too many login attempts. Please wait a few minutes and try again.",
            "danger",
        )
        return flask.render_template("login.html", form=LoginForm()), 429
    message = "Too many requests. Please wait a few minutes and try again."
    return flask.render_template("message.html", message=message), 429


def create_url_prefix_middleware(wsgi_app, url_prefix):
    def middleware(environ, start_response):
        path_info = environ["PATH_INFO"]
        if path_info.startswith(url_prefix):
            environ["PATH_INFO"] = path_info[len(url_prefix) :]  # noqa: E203
            environ["SCRIPT_NAME"] += url_prefix
        return wsgi_app(environ, start_response)

    return middleware


def create_cli_commands(app):
    app.cli.add_command(check_new_factsheets_urls)
    app.cli.add_command(dataset_manager)
    app.cli.add_command(factsheet_manager)
    app.cli.add_command(fix_manual)
    app.cli.add_command(generate_new_period)
    app.cli.add_command(generate_new_factsheets_urls)
    app.cli.add_command(dumpdata)
    app.cli.add_command(import_greece)
    app.cli.add_command(import_new_data)
    app.cli.add_command(loaddata)
    app.cli.add_command(pre_fill_wiki_changes_habitat)
    app.cli.add_command(pre_fill_wiki_changes_species)
    app.cli.add_command(role_manager)
    app.cli.add_command(set_new_factsheets_urls)
    app.cli.add_command(user_manager)
