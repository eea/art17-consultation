import flask
import ldap
import pytest
from mock import patch
from passlib.hash import ldap_salted_sha1

from art17 import models

from .conftest import create_user


def _login(client, username, password, status="*"):
    # LoginForm enforces CSRF itself, so submit the real form from the page
    page = client.get(flask.url_for("auth.login"))
    form = next(f for f in page.forms.values() if "username" in f.fields)
    form["username"] = username
    form["password"] = password
    return form.submit(status=status)


def _set_password(user_id, hashed, is_ldap=False):
    user = models.db.session.get(models.RegisteredUser, user_id)
    user.password = hashed
    user.is_ldap = is_ldap
    models.db.session.commit()
    return user


def _user(user_id):
    models.db.session.expire_all()
    return models.db.session.get(models.RegisteredUser, user_id)


@pytest.fixture
def ldap_conn():
    with patch("art17.models.get_ldap_connection") as conn:
        yield conn


@pytest.fixture
def ldap_rejects(ldap_conn):
    ldap_conn.return_value.simple_bind_s.side_effect = ldap.INVALID_CREDENTIALS
    return ldap_conn


def test_local_user_logs_in_and_sha1_hash_is_upgraded(
    app, set_auth, client, ldap_rejects
):
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))

    response = _login(client, "foo", "p455w4rd")
    assert response.status_code == 302
    assert _user("foo").password.startswith("$argon2")

    # the upgraded hash keeps working
    client.post(flask.url_for("auth.logout"))
    assert _login(client, "foo", "p455w4rd").status_code == 302


def test_local_user_wrong_password(app, set_auth, client, ldap_rejects):
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))
    response = _login(client, "foo", "wrong")
    assert response.status_code == 200
    assert "Invalid username or password" in response.text
    assert _user("foo").password.startswith("{SSHA}")  # not upgraded


def test_ldap_user_cannot_use_stale_local_password(
    app, set_auth, client, ldap_rejects
):
    # EIONET password changed, but an old copy of the hash is still in the DB
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("old_eionet_pw"), is_ldap=True)
    response = _login(client, "foo", "old_eionet_pw")
    assert response.status_code == 200
    assert "Invalid username or password" in response.text


@pytest.mark.parametrize("stored", [None, "", "not-a-hash"])
def test_missing_or_corrupt_hash_fails_cleanly(
    app, set_auth, client, ldap_rejects, stored
):
    create_user("foo")
    _set_password("foo", stored)
    response = _login(client, "foo", "whatever")
    assert response.status_code == 200
    assert "Invalid username or password" in response.text


def test_new_eionet_user_has_no_local_password(
    app, set_auth, client, ldap_conn, ldap_user_info
):
    ldap_user_info["foo"] = {
        "full_name": "Foo Bar",
        "organisation": "EEA",
        "job_title": "Expert",
        "email": "foo@example.com",
    }
    response = _login(client, "foo", "eionet_pw")
    assert response.status_code == 302
    user = _user("foo")
    assert user.is_ldap
    assert user.password is None
    assert user.name == "Foo Bar"


def test_ldap_dn_is_escaped(app, set_auth, client, ldap_rejects):
    _login(client, "foo,ou=Admins", "secret")
    user_dn = ldap_rejects.return_value.simple_bind_s.call_args[0][0]
    assert user_dn == "uid=foo\\,ou\\=Admins,ou=Users,o=EIONET,l=Europe"


def test_empty_password_never_reaches_ldap(app, set_auth):
    with patch("art17.models.get_ldap_connection") as conn:
        with pytest.raises(ldap.INVALID_CREDENTIALS):
            models.RegisteredUser.try_login("foo", "")
        assert not conn.called


def test_ldap_down_local_user_can_still_log_in(app, set_auth, client, ldap_conn):
    ldap_conn.return_value.simple_bind_s.side_effect = ldap.SERVER_DOWN
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))
    assert _login(client, "foo", "p455w4rd").status_code == 302


def test_ldap_down_shows_message(app, set_auth, client, ldap_conn):
    ldap_conn.return_value.simple_bind_s.side_effect = ldap.TIMEOUT
    response = _login(client, "eionet_user", "secret")
    assert response.status_code == 200
    assert "temporarily unavailable" in response.text


def test_ldap_connection_has_timeouts(app):
    from art17.models import get_ldap_connection

    app.config.update(
        EEA_LDAP_PROTOCOL="ldap",
        EEA_LDAP_SERVER="localhost",
        EEA_LDAP_PORT="389",
        EEA_LDAP_TIMEOUT=7,
    )
    conn = get_ldap_connection()
    assert conn.get_option(ldap.OPT_NETWORK_TIMEOUT) == 7
    assert conn.get_option(ldap.OPT_TIMEOUT) == 7


def test_new_passwords_are_hashed_with_argon2(app, set_auth):
    from art17.auth.security import encrypt_password

    assert encrypt_password("p455w4rd").startswith("$argon2")


def test_login_is_rate_limited(app, set_auth, client, ldap_rejects):
    app.config["LOGIN_RATE_LIMIT"] = "3 per minute"
    for _ in range(3):
        assert _login(client, "nobody", "wrong").status_code == 200
    client.get(flask.url_for("auth.login"))  # GET is not limited
    response = _login(client, "nobody", "wrong")
    assert response.status_code == 429
    assert "Too many login attempts" in response.text


def test_forgot_password_is_rate_limited(app, set_auth, client, outbox):
    app.config["ACCOUNT_RATE_LIMIT"] = "2 per minute"
    url = flask.url_for("security.forgot_password")
    for _ in range(2):
        assert client.post(url, {"email": "a@example.com"}, status="*").status_code != 429
    response = client.post(url, {"email": "a@example.com"}, status="*")
    assert response.status_code == 429
    assert "Too many requests" in response.text


def test_register_local_is_rate_limited(app, set_auth, client):
    app.config["ACCOUNT_RATE_LIMIT"] = "1 per minute"
    url = flask.url_for("auth.register_local")
    assert client.post(url, {}, status="*").status_code != 429
    assert client.post(url, {}, status="*").status_code == 429


def test_flask_security_login_redirects_to_art17_login(app, set_auth, client):
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))
    response = client.post(
        "/login", {"email": "foo@example.com", "password": "p455w4rd"}, status="*"
    )
    assert response.status_code == 302
    assert response.location.endswith(flask.url_for("auth.login", _external=False))


def test_inactive_user_cannot_log_in(app, set_auth, client, ldap_rejects):
    user = create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))
    user.active = False
    models.db.session.commit()

    response = _login(client, "foo", "p455w4rd")

    assert response.status_code == 200
    assert "Your account is not active" in response.text


def test_session_ends_when_deactivated_or_password_changes(app):
    from art17.auth.views import load_user

    user = create_user("foo")
    session_id = user.get_id()
    assert load_user(session_id) == user

    user.password = "new hash"
    models.db.session.commit()
    assert load_user(session_id) is None
    assert load_user(user.get_id()) == user

    session_id = user.get_id()
    user.active = False
    models.db.session.commit()
    assert load_user(session_id) is None
    assert load_user(user.get_id()) is None


def test_eionet_login_does_not_open_local_account(app, set_auth, client, ldap_conn):
    # LDAP accepts the password of an EIONET account named like a local user
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("local-pw"))

    response = _login(client, "foo", "eionet-pw")
    assert response.status_code == 200
    assert "Invalid username or password" in response.text

    # the local password still works
    assert _login(client, "foo", "local-pw").status_code == 302


def test_logout_needs_a_post(app, set_auth, client, ldap_rejects):
    create_user("foo")
    _set_password("foo", ldap_salted_sha1.hash("p455w4rd"))
    _login(client, "foo", "p455w4rd")

    # a link (GET) only shows a confirmation page
    page = client.get(flask.url_for("auth.logout"))
    assert page.status_code == 200
    assert "Do you want to log out?" in page.text
    assert "You are logged in as" in client.get("/").text

    client.post(flask.url_for("auth.logout"))
    assert "You are logged in as" not in client.get("/").text


def test_username_characters_are_restricted(app, set_auth, client, ldap_user_info):
    page = client.get(flask.url_for("auth.register_local"))
    form = next(f for f in page.forms.values() if "id" in f.fields)
    form["id"] = "a');alert(1);('"
    response = form.submit()
    assert "The username can contain only letters" in response.text
