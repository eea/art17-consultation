import os
from collections import defaultdict
from datetime import datetime, timezone

import flask
import ldap
from flask import (
    Response,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user as c_user
from flask_login import login_user, logout_user
from flask_mail import Message
from flask_principal import PermissionDenied
from flask_security import user_registered
from flask_security.forms import ChangePasswordForm, ResetPasswordForm
from flask_security.recoverable import (
    reset_password_token_status,
    send_reset_password_instructions,
)
from flask_security.registerable import register_user
from flask_security.utils import get_message, get_url
from markupsafe import Markup
from werkzeug.datastructures import ImmutableMultiDict
from werkzeug.local import LocalProxy

from art17 import models
from art17.auth import auth, login_manager
from art17.auth.common import (
    activate_and_notify_admin,
    add_default_role,
    check_dates,
    get_ldap_user_info,
    require_admin,
    safe_send_mail,
    set_user_active,
)
from art17.auth.forms import DatasetForm, LoginForm
from art17.auth.security import (
    AnonymousUser,
    Art17AdminEditUserForm,
    Art17LDAPRegisterForm,
    Art17LocalRegisterForm,
    current_user,
    encrypt_password,
    verify_and_update,
)
from art17.limiter import account_rate_limit, limiter, login_rate_limit
from art17.common import (
    before_consultation,
    consultation_ended,
    HOMEPAGE_VIEW_NAME,
    get_config,
)

LOGIN_TEMPLATE = "login.html"
MESSAGE_TEMPLATE = "message.html"
USERS_VIEW = ".users"


def user_registered_sighandler(
    app, user, confirm_token, confirmation_token, form_data=None
):
    add_default_role(user)


user_registered.connect(user_registered_sighandler)


@auth.app_errorhandler(PermissionDenied)
def handle_permission_denied(error):
    html = render_template("auth/permission_denied.html")
    return Response(html, status=403)


@auth.route("/auth/register/local", methods=["GET", "POST"])
@limiter.limit(account_rate_limit, methods=["POST"])
@check_dates
def register_local():
    form = Art17LocalRegisterForm(flask.request.form)
    if form.validate_on_submit():
        datastore = current_app.extensions["security"].datastore

        user = register_user(form)
        password = form.to_dict(only_user=True).get("password")
        encrypted_password = encrypt_password(password)
        user.password = encrypted_password
        datastore.commit()
        message = Markup(
            "Your account was created. Please login <a href='{}'>here</a>."
        ).format(url_for("auth.login"))
        return render_template(MESSAGE_TEMPLATE, message=message)
    return render_template(
        "auth/register_local.html",
        **{
            "register_user_form": form,
        },
    )


@auth.route("/auth/create_local", methods=["GET", "POST"])
@require_admin
def admin_create_local():
    form = Art17LocalRegisterForm(request.form)

    if form.validate_on_submit():
        kwargs = form.to_dict(only_user=True)
        plaintext_password = kwargs["password"]
        encrypted_password = encrypt_password(plaintext_password)
        datastore = current_app.extensions["security"].datastore
        user = datastore.create_user(**kwargs)
        user.confirmed_at = datetime.now(timezone.utc)
        set_user_active(user, True)
        user.password = encrypted_password
        datastore.commit()
        add_default_role(user)
        flash("User %s created successfully." % kwargs["id"], "success")
        return redirect(url_for(USERS_VIEW))

    return render_template(
        "auth/register_local.html",
        **{
            "register_user_form": form,
        },
    )


def _get_initial_ldap_data(user_id):
    ldap_user_info = get_ldap_user_info(user_id)
    if ldap_user_info is None:
        return None
    return {
        "name": ldap_user_info.get("full_name"),
        "institution": ldap_user_info.get("organisation"),
        "qualification": ldap_user_info.get("job_title"),
        "email": ldap_user_info.get("email"),
    }


@auth.route("/auth/register/ldap", methods=["GET", "POST"])
@check_dates
def register_ldap():
    # TODO maybe remove as the user is now registered on first LDAP login
    user_credentials = g.get("user_credentials", {})
    user_id = user_credentials.get("user_id")

    if not user_credentials.get("is_ldap_user"):
        if user_id:
            message = "You are already logged in."
            return render_template(MESSAGE_TEMPLATE, message=message)

        else:
            message = (
                'First log into your EIONET account by clicking "login" '
                "at the top of the page."
            )
            return render_template(MESSAGE_TEMPLATE, message=message)

    if user_id and current_user.id:
        return render_template(
            "auth/register_ldap_exists.html",
            **{
                "admin_email": get_config().admin_email,
            },
        )
    initial_data = _get_initial_ldap_data(user_id)
    form = Art17LDAPRegisterForm(ImmutableMultiDict(initial_data))

    if request.method == "POST":
        form = Art17LDAPRegisterForm(request.form)
        form.name.data = initial_data.get("name", "")
        form.email.data = initial_data.get("email", "")
        if form.validate():
            datastore = current_app.extensions["security"].datastore
            user = datastore.create_user(
                id=user_id,
                is_ldap=True,
                password=None,
                confirmed_at=datetime.now(timezone.utc),
                **form.to_dict(),
            )
            datastore.commit()
            flash(
                "Eionet account %s has been activated" % user_id,
                "success",
            )
            add_default_role(user)
            activate_and_notify_admin(current_app, user)
            return render_template("auth/register_ldap_done.html")

    return render_template(
        "auth/register_ldap.html",
        **{
            "already_registered": g.get("user") is not None,
            "user_id": user_id,
            "register_user_form": form,
        },
    )


@auth.route("/auth/create_ldap", methods=["GET", "POST"])
@require_admin
def admin_create_ldap():
    # first step: typed in the form; second step: in the URL of the form
    user_id = request.form.get("user_id") or request.args.get("user_id")
    if user_id is None:
        return render_template("auth/register_ldap_enter_user_id.html")

    if models.db.session.get(models.RegisteredUser, user_id) is not None:
        flash('User "%s" already registered.' % user_id, "error")
        return redirect(url_for(".admin_create_ldap"))
    initial_data = _get_initial_ldap_data(user_id)
    if initial_data is None:
        flash('User "%s" not found in Eionet.' % user_id, "error")
        return redirect(url_for(".admin_create_ldap"))
    if "_fields_from_ldap" in request.form:
        form = Art17LDAPRegisterForm(ImmutableMultiDict(initial_data))
    else:
        form = Art17LDAPRegisterForm(
            request.form,
            data={
                "name": initial_data.get("name", ""),
                "email": initial_data.get("email", ""),
            },
        )
        if form.validate():
            kwargs = form.to_dict(only_user=True)
            kwargs["id"] = user_id
            kwargs["is_ldap"] = True
            datastore = current_app.extensions["security"].datastore
            user = datastore.create_user(**kwargs)
            user.confirmed_at = datetime.now(timezone.utc)
            set_user_active(user, True)
            datastore.commit()
            add_default_role(user)
            flash(
                "User %s created successfully." % kwargs["id"],
                "success",
            )
            return redirect(url_for(USERS_VIEW))

    return render_template(
        "auth/register_ldap.html",
        **{
            "user_id": user_id,
            "register_user_form": form,
            "form_action": url_for(".admin_create_ldap", user_id=user_id),
        },
    )


@auth.route("/auth/me", methods=["GET"])
def me():
    return render_template("auth/me.html")


@auth.route("/auth/change_password", methods=["GET", "POST"])
def change_password():
    if current_user.is_anonymous:
        message = "You must log in before changing your password."
        return render_template(MESSAGE_TEMPLATE, message=message)

    if current_user.is_ldap:
        message = (
            "Your password can be changed only from the EIONET website "
            + "("
            + os.environ.get("EEA_PASSWORD_RESET")
            + ")."
        )
        return render_template(MESSAGE_TEMPLATE, message=message)

    form = ChangePasswordForm()
    if form.validate_on_submit():

        current_user.password = encrypt_password(form.new_password.data)
        models.db.session.add(current_user)
        models.db.session.commit()
        models.db.session.commit()
        msg = "Your password has been changed. Please log in again."
        flash(msg, "success")
        return redirect(url_for(HOMEPAGE_VIEW_NAME))

    return render_template(
        "auth/change_password.html",
        **{
            "form": form,
        },
    )


def get_roles_for_all_users():
    roles_query = models.db.session.query(
        models.roles_users.c.registered_users_user,
        models.Role.name,
    ).join(
        models.Role,
        models.roles_users.c.role_id == models.Role.id,
    )

    rv = defaultdict(list)
    for user_id, role_name in roles_query:
        rv[user_id].append(role_name)
    return dict(rv)


def send_role_change_notification(user, new_roles):
    app = current_app
    role_description = {row.name: row.description for row in models.Role.query}
    msg = Message(
        subject="Role update on the Biological Diversity website",
        sender=app.config["SECURITY_EMAIL_SENDER"],
        recipients=[user.email],
    )
    msg.body = render_template(
        "auth/email_user_role_change.txt",
        **{
            "user": user,
            "new_roles": [role_description[r] for r in new_roles],
        },
    )
    safe_send_mail(app, msg)


@auth.route("/auth/users", methods=["GET"])
@require_admin
def users():
    user_query = models.RegisteredUser.query.order_by(models.RegisteredUser.id)
    dataset = models.Dataset.query.order_by(models.Dataset.id.desc()).first()
    countries = (
        models.DicCountryCode.query.with_entities(
            models.DicCountryCode.codeEU, models.DicCountryCode.name
        )
        .filter(models.DicCountryCode.dataset_id == dataset.id)
        .distinct()
        .order_by(models.DicCountryCode.name)
        .all()
    )
    return render_template(
        "auth/users.html",
        **{
            "user_list": user_query.all(),
            "role_map": get_roles_for_all_users(),
            "countries": dict(countries),
        },
    )


@auth.route("/auth/users/<user_id>", methods=["GET", "POST"])
@require_admin
def admin_user(user_id):
    user = models.RegisteredUser.query.get_or_404(user_id)
    current_user_roles = [r.name for r in user.roles]
    all_roles = (
        models.Role.query.with_entities(models.Role.name, models.Role.description)
        .order_by(models.Role.id)
        .all()
    )

    if request.method == "POST":
        if request.form.get("btn") == "delete":
            # delete from local database
            user = models.db.session.get(models.RegisteredUser, user_id)
            models.db.session.delete(user)
            models.db.session.commit()
            flash("User %s has successfully been deleted" % user_id, "success")
            return redirect(url_for(USERS_VIEW))
        else:
            user_form = Art17AdminEditUserForm(request.form, obj=user)
            if user_form.validate():
                # manage status
                set_user_active(user, user_form.active.data)

                # manage roles
                datastore = current_app.extensions["security"].datastore
                new_roles = request.form.getlist("roles")
                expandable_roles = filter(
                    lambda k: k not in new_roles, current_user_roles
                )
                for role in new_roles:
                    datastore.add_role_to_user(user, role)
                for role in expandable_roles:
                    datastore.remove_role_from_user(user, role)
                datastore.commit()

                # manage user info
                user_form.populate_obj(user)
                models.db.session.commit()

                # manage role notifications
                if request.form.get("notify_user", type=bool):
                    send_role_change_notification(user, new_roles)

                flash("User information updated for %s" % user_id, "success")
                return redirect(url_for(USERS_VIEW))
    else:
        user_form = Art17AdminEditUserForm(obj=user)

    return render_template(
        "auth/admin_user.html",
        **{
            "user": user,
            "user_form": user_form,
            "current_user_roles": current_user_roles,
            "all_roles": dict(all_roles),
        },
    )


@auth.route("/auth/users/<user_id>/reset_password", methods=["GET", "POST"])
@require_admin
def admin_user_reset_password(user_id):
    user = models.RegisteredUser.query.get_or_404(user_id)
    if user.is_ldap:
        message = (
            "The password can be changed only from the EIONET website "
            + "("
            + os.environ.get("EEA_PASSWORD_RESET")
            + ")."
        )
        return render_template(MESSAGE_TEMPLATE, message=message)

    form = ResetPasswordForm()
    form.user = user

    if form.validate_on_submit():
        user.password = encrypt_password(form.password.data)
        models.db.session.commit()
        msg = "Password successfully reseted."
        flash(msg, "success")
    return render_template(
        "auth/admin_user_reset_password.html",
        **{
            "user": user,
            "form": form,
        },
    )


@auth.route("/admin/dataset/", methods=["GET"])
@require_admin
def dataset_list():
    ds = models.Dataset.query.all()
    return render_template("admin/dataset_list.html", datasets=ds)


@auth.route("/admin/dataset/<dataset_id>", methods=["GET", "POST"])
@require_admin
def dataset_edit(dataset_id):
    try:
        dataset_id = int(dataset_id)
    except ValueError:
        return "Bad request", 400
    dataset = models.Dataset.query.get_or_404(dataset_id)

    if request.method == "POST":
        form = DatasetForm(request.form)
        if form.validate():
            form.populate_obj(dataset)
            models.db.session.commit()
            flash("Dataset updated")
            return redirect(url_for(".dataset_list"))
    else:
        form = DatasetForm(obj=dataset)
    return render_template("admin/dataset_edit.html", dataset=dataset, form=form)


@login_manager.user_loader
def load_user(id=None):
    """The session holds the user's fs_uniquifier (see RegisteredUser.get_id):
    sessions end when it changes (new password) or the user is deactivated."""
    if not id:
        return None
    user = models.RegisteredUser.query.filter_by(fs_uniquifier=id).first()
    if user is None or not user.is_active:
        return None
    return user


@auth.before_request
def get_current_user():
    g.user = AnonymousUser() if not c_user.is_authenticated else c_user


def try_local_login(username, password):
    """Check a local (non-EIONET) account's password; True if it matches."""
    user = models.RegisteredUser.query.filter_by(id=username).first()
    if not user:
        return False
    # EIONET accounts must authenticate against LDAP, never a local hash
    valid, new_hash = verify_and_update(password, user)
    if not valid:
        return False
    if new_hash:
        # Silently move the user from ldap_salted_sha1 to argon2
        user.password = new_hash
        models.db.session.commit()
    return True


@auth.route("/auth/login", methods=["GET", "POST"])
@limiter.limit(login_rate_limit, methods=["POST"])
def login():
    if current_user.is_authenticated:
        flash("You are already logged in.")
        return redirect(url_for(HOMEPAGE_VIEW_NAME))

    form = LoginForm(request.form)

    if request.method == "POST" and form.validate():
        username = request.form.get("username")
        password = request.form.get("password")

        user = models.RegisteredUser.query.filter_by(id=username).first()

        if user and user.has_role("stakeholder") and consultation_ended():
            flash("Authenticating is not allowed as the consultation has ended.")
            return redirect(url_for(HOMEPAGE_VIEW_NAME))

        try:
            models.RegisteredUser.try_login(username, password)
            if user and not user.is_ldap:
                # An EIONET account with the same username as a local account:
                # the local account opens only with its own (local) password.
                current_app.logger.warning(
                    "EIONET login %r refused for the local account", username
                )
                if not try_local_login(username, password):
                    flash("Invalid username or password. Please try again.", "danger")
                    return render_template(LOGIN_TEMPLATE, form=form)
        except ldap.INVALID_CREDENTIALS:
            if not try_local_login(username, password):
                flash("Invalid username or password. Please try again.", "danger")
                return render_template(LOGIN_TEMPLATE, form=form)
        except ldap.LDAPError:
            # LDAP down/timing out: local accounts can still log in
            current_app.logger.exception("LDAP error during login of %r", username)
            if not try_local_login(username, password):
                flash(
                    "The Eionet login service is temporarily unavailable. "
                    "Please try again later.",
                    "danger",
                )
                return render_template(LOGIN_TEMPLATE, form=form)

        if not user:
            if before_consultation() or consultation_ended():
                flash(
                    "Registration is closed as the consultation is not open.",
                    "danger",
                )
                return redirect(url_for(HOMEPAGE_VIEW_NAME))
            data = _get_initial_ldap_data(username) or {}
            user = models.RegisteredUser(
                id=username,
                fs_uniquifier=f"{username}_fs",
                name=data.get("name"),
                qualification=data.get("qualification"),
                email=data.get("email"),
                institution=data.get("institution"),
                # EIONET users authenticate via LDAP; no local password copy
                password=None,
                is_ldap=True,
                account_date=datetime.now(),
            )
            models.db.session.add(user)
            add_default_role(user)
            models.db.session.commit()
        if not login_user(user):
            # deactivated by an admin
            flash(
                "Your account is not active. Please contact the administrator.",
                "danger",
            )
            return render_template(LOGIN_TEMPLATE, form=form)
        g.user = user
        flash("You have successfully logged in.", "success")
        return redirect(url_for(HOMEPAGE_VIEW_NAME))

    if form.errors:
        flash(form.errors, "danger")

    return render_template(LOGIN_TEMPLATE, form=form)


@auth.route("/auth/logout", methods=["GET", "POST"])
def logout():
    # a POST (with the CSRF token): a link on another site cannot log users out
    if request.method == "POST":
        logout_user()
        return redirect(url_for(HOMEPAGE_VIEW_NAME))
    if current_user.is_anonymous:
        return redirect(url_for(HOMEPAGE_VIEW_NAME))
    return render_template("auth/logout.html")


@auth.route("/auth/reset/<token>", methods=["POST"])
def reset_password(token):
    """View function that handles a reset password request."""
    _security = LocalProxy(lambda: current_app.extensions["security"])

    expired, invalid, user = reset_password_token_status(token)

    if not user or invalid:
        invalid = True
        flask.flash(*get_message("INVALID_RESET_PASSWORD_TOKEN"))

    if expired:
        send_reset_password_instructions(user)
        flask.flash(
            *get_message(
                "PASSWORD_RESET_EXPIRED",
                email=user.email,
                within=current_app.config["SECURITY_RESET_PASSWORD_WITHIN"],
            )
        )
    if invalid or expired:
        return redirect(url_for("security.forgot_password"))

    form = ResetPasswordForm()
    form.user = user

    if form.validate_on_submit():
        datastore = current_app.extensions["security"].datastore
        encrypted_password = encrypt_password(form.password.data)
        user.password = encrypted_password
        datastore.commit()
        flask.flash(*get_message("PASSWORD_RESET"))
        return redirect(
            get_url(current_app.config["SECURITY_POST_RESET_VIEW"])
            or get_url(current_app.config["SECURITY_LOGIN_URL"])
        )

    return _security.render_template(
        current_app.config["SECURITY_RESET_PASSWORD_TEMPLATE"],
        reset_password_form=form,
        reset_password_token=token,
        **_security._run_ctx_processor("reset_password"),
    )
