import flask
from flask_login import LoginManager
from flask_security import Security

from art17.auth.security import Art17ForgotPasswordForm, UserDatastore, current_user
from art17.common import HOMEPAGE_VIEW_NAME
from art17.limiter import account_rate_limit, limiter
from art17.models import RegisteredUser, Role, db

auth = flask.Blueprint("auth", __name__)

login_manager = LoginManager()


@auth.record
def setup_auth_handlers(state):
    app = state.app

    app.config.update(
        {
            "SECURITY_CONFIRMABLE": False,
            "SECURITY_POST_CONFIRM_VIEW": HOMEPAGE_VIEW_NAME,
            # New hashes use argon2; old ldap_salted_sha1 hashes are still
            # accepted and upgraded on the user's next local login.
            "SECURITY_PASSWORD_HASH": "argon2",
            "SECURITY_PASSWORD_SCHEMES": ["argon2", "ldap_salted_sha1"],
            "SECURITY_DEPRECATED_PASSWORD_SCHEMES": ["ldap_salted_sha1"],
            # No HMAC pre-hash, so SECURITY_PASSWORD_SALT is not used for
            # passwords and hashes don't depend on any configured secret.
            "SECURITY_PASSWORD_SINGLE_HASH": ["argon2", "ldap_salted_sha1"],
            # only used for tokens Flask-Security signs (not for passwords)
            "SECURITY_PASSWORD_SALT": app.config.get(
                "SECURITY_PASSWORD_SALT", "salted"
            ),
            "SECURITY_SEND_PASSWORD_CHANGE_EMAIL": True,
            "SECURITY_EMAIL_SUBJECT_REGISTER": (
                "Please confirm your email address for "
                "the Biological Diversity website"
            ),
            "SECURITY_MSG_EMAIL_CONFIRMED": (
                (
                    "Your email has been confirmed. You can now log in by "
                    "clicking the link at the top."
                ),
                "success",
            ),
            "SECURITY_RECOVERABLE": True,
            "SECURITY_RESET_URL": "/auth/recover_password",
            # Same response for local, Eionet and unknown accounts; the reset email
            # is only sent to local accounts (see Art17ForgotPasswordForm).
            "SECURITY_RETURN_GENERIC_RESPONSES": True,
            "SECURITY_MSG_PASSWORD_RESET_REQUEST": (
                "If that email address belongs to a local account, you will "
                "receive an email describing how to reset your password.",
                "info",
            ),
            "SECURITY_POST_LOGIN_VIEW": HOMEPAGE_VIEW_NAME,
            "SECURITY_MSG_PASSWORD_RESET": (
                "You have successfully reset your password.",
                "success",
            ),
            "SECURITY_RESET_PASSWORD_TEMPLATE": "auth/reset_password_local.html",
            "SECURITY_POST_RESET_VIEW": HOMEPAGE_VIEW_NAME,
            "SECURITY_FORGOT_PASSWORD_TEMPLATE": "auth/forgot_password.html",
        }
    )

    app.jinja_env.globals["AUTH_BLUEPRINT_INSTALLED"] = True
    Security(
        datastore=UserDatastore(
            db,
            RegisteredUser,
            Role,
        ),
        app=app,
        forgot_password_form=Art17ForgotPasswordForm,
    )

    security_state = app.extensions["security"]
    security_state.pwd_context.update(ldap_salted_sha1__salt_size=7)

    # Flask-Security's own /login checks local passwords (but can't log in,
    # login_user is disabled) - an unthrottled password oracle. Send everyone
    # to the art17 login view instead.
    app.view_functions["security.login"] = lambda: flask.redirect(
        flask.url_for("auth.login")
    )
    # Forgot-password sends emails: throttle it like registration
    app.view_functions["security.forgot_password"] = limiter.limit(
        account_rate_limit, methods=["POST"]
    )(app.view_functions["security.forgot_password"])


import art17.auth.views  # make sure views get registered on the blueprint
