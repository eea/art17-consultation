import urllib.parse

import pytest

from art17 import models
from art17.utils import sanitize_html

from .conftest import create_user, force_login
from .factories import CommentFactory, SpeciesManualAssessmentFactory

COMMENTS_URL = (
    urllib.parse.quote("/species/comments/6/Canis lupus/BOR/someuser/") + "?MS=EU27"
)


@pytest.fixture
def setup(app):
    # a stakeholder's assessment: its comments can be read by everybody
    create_user("someuser", ["stakeholder"])
    SpeciesManualAssessmentFactory()
    CommentFactory()
    models.db.session.commit()


@pytest.mark.parametrize(
    "html, expected",
    [
        ("<p>ok</p><script>alert(1)</script>", "<p>ok</p>"),
        ('<p onclick="alert(1)">hi</p><img src=x onerror=alert(1)>', "<p>hi</p>"),
        ('<a href="javascript:alert(1)">x</a>', '<a rel="noopener noreferrer">x</a>'),
        (
            '<span style="background:url(http://evil);color:red">t</span>',
            '<span style="color:red">t</span>',
        ),
        (
            "<!--[if gte mso 9]><xml><w:WordDocument>Normal</w:WordDocument></xml>"
            '<![endif]--><p style="text-align:justify"><strong>Word</strong></p>',
            '<p style="text-align:justify"><strong>Word</strong></p>',
        ),
        (
            '<ul><li><a href="https://eea.europa.eu" target="_blank">link</a></li></ul>',
            '<ul><li><a href="https://eea.europa.eu" target="_blank" '
            'rel="noopener noreferrer">link</a></li></ul>',
        ),
        # classes are dropped: page scripts bind actions to them (.delete-btn)
        (
            '<a class="btn-text" href="https://evil.example/x.js">x</a>',
            '<a href="https://evil.example/x.js" rel="noopener noreferrer">x</a>',
        ),
        (None, ""),
    ],
)
def test_sanitize_html(html, expected):
    assert sanitize_html(html) == expected


def test_comment_sanitized_on_save(app, client, setup, set_auth):
    user = create_user("newuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)

    client.post(COMMENTS_URL, {"comment": "<p>Hello</p><script>alert(1)</script>"})

    comment = models.Comment.query.filter_by(author_id="newuser").one()
    assert comment.comment == "<p>Hello</p>"


def test_stored_comment_sanitized_on_render(app, client, setup, set_auth):
    models.Comment.query.one().comment = "<p>Legacy</p><script>alert(1)</script>"
    models.db.session.commit()
    user = create_user("adminuser", ["admin"])
    force_login(client, user.fs_uniquifier)

    resp = client.get(COMMENTS_URL)

    assert "<p>Legacy</p>" in resp.text
    assert "alert(1)" not in resp.text


def test_csrf_token_required(app, client, setup, set_auth):
    app.config["WTF_CSRF_ENABLED"] = True
    user = create_user("newuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)

    resp = client.post(COMMENTS_URL, {"comment": "<p>Forged</p>"}, expect_errors=True)
    assert resp.status_code == 400

    form = client.get(COMMENTS_URL).forms["theform"]
    form["comment"] = "<p>Genuine</p>"
    assert form.submit().status_code == 302
    assert models.Comment.query.filter_by(author_id="newuser").count() == 1


def test_csrf_over_https_without_referrer(app, client, setup, set_auth):
    # production sends "Referrer-Policy: no-referrer", so browsers omit Referer
    app.config["WTF_CSRF_ENABLED"] = True
    https = {"wsgi.url_scheme": "https"}
    user = create_user("newuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)

    form = client.get(COMMENTS_URL, extra_environ=https).forms["theform"]
    # client.post (unlike form.submit) does not add a Referer header
    resp = client.post(
        COMMENTS_URL,
        {"csrf_token": form["csrf_token"].value, "comment": "<p>Genuine</p>"},
        extra_environ=https,
    )

    assert "Referer" not in resp.request.headers
    assert resp.status_code == 302


# --- comments: actions are POSTs, on the record's own comments ---


def test_anonymous_cannot_permanently_delete_a_comment(app, client, setup, set_auth):
    comment_id = models.Comment.query.one().id
    url = COMMENTS_URL + f"&delete={comment_id}&perm=1"

    # a link (GET) does nothing
    client.get(url, expect_errors=True)
    assert models.Comment.query.count() == 1

    resp = client.post(url, expect_errors=True)
    assert resp.status_code == 403
    assert models.Comment.query.count() == 1


def test_other_user_cannot_permanently_delete_a_comment(app, client, setup, set_auth):
    user = create_user("newuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)
    comment_id = models.Comment.query.one().id

    resp = client.post(COMMENTS_URL + f"&delete={comment_id}&perm=1", expect_errors=True)
    assert resp.status_code == 403
    assert models.Comment.query.count() == 1


def test_author_permanently_deletes_own_comment(app, client, setup, set_auth):
    user = create_user("testuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)
    comment_id = models.Comment.query.one().id

    resp = client.post(COMMENTS_URL + f"&delete={comment_id}&perm=1")
    assert resp.status_code == 302
    assert models.Comment.query.count() == 0


def test_comment_of_another_record_is_not_found(app, client, setup, set_auth):
    SpeciesManualAssessmentFactory(region="ALP")
    other = CommentFactory(id=99, region="ALP")
    models.db.session.commit()
    admin = create_user("adminuser", ["admin"])
    force_login(client, admin.fs_uniquifier)

    resp = client.post(COMMENTS_URL + f"&delete={other.id}&perm=1", expect_errors=True)
    assert resp.status_code == 404
    assert models.db.session.get(models.Comment, 99) is not None


# --- XSS ---


def test_parse_semicolon_escapes_reported_values(app):
    from art17.summary.views import _parse_semicolon

    assert _parse_semicolon("<img src=x onerror=alert(1)>;b") == (
        "&lt;img src=x onerror=alert(1)&gt;<br/>b"
    )


def test_comment_badge_has_no_inline_handler(app):
    import glob

    for path in glob.glob("art17/templates/**/*.html", recursive=True):
        with open(path) as f:
            text = f.read()
        assert "onclick=" not in text, path
        assert "<script>" not in text, path


# --- headers ---


def test_security_headers(app, client, setup, set_auth):
    resp = client.get("/")
    csp = resp.headers["Content-Security-Policy"]
    assert "script-src 'self' 'nonce-" in csp
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert "object-src 'none'" in csp
    assert resp.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert f'nonce="{nonce}"' in resp.text


def test_sentry_csp_report_uri():
    from art17.headers import sentry_csp_report_uri

    assert sentry_csp_report_uri("https://abc@o1.ingest.sentry.io/42") == (
        "https://o1.ingest.sentry.io/api/42/security/?sentry_key=abc"
    )
    assert sentry_csp_report_uri("not a dsn") is None


# --- other endpoints ---


def test_crashme_only_in_debug(app, client):
    assert client.get("/_crashme", expect_errors=True).status_code == 404


@pytest.mark.parametrize(
    "roles, status",
    [(None, 403), (["stakeholder"], 403), (["assessor"], 403), (["admin"], 200)],
)
@pytest.mark.parametrize("kind", ["species", "habitat"])
def test_assessors_list_is_for_admins(app, client, set_auth, kind, roles, status):
    if roles is not None:
        user = create_user("someone", roles)
        force_login(client, user.fs_uniquifier)
    resp = client.get(f"/{kind}/progress/assessors?period=6", expect_errors=True)
    assert resp.status_code == status


def test_anonymous_cannot_mark_datasheet_revised(app, client, set_auth):
    from .factories import WikiChangeFactory, WikiFactory

    WikiFactory()
    WikiChangeFactory(revised=False)
    models.db.session.commit()

    resp = client.post(
        "/species/summary/datasheet/?period=6&subject=Canis%20lupus&region=",
        {"revised": "y"},
        expect_errors=True,
    )
    assert resp.status_code == 403
    assert models.WikiChange.query.one().revised is False


def test_admin_has_no_file_upload(app, client, set_auth):
    admin = create_user("adminuser", ["admin"])
    force_login(client, admin.fs_uniquifier)
    assert client.get("/admin/file_upload/", expect_errors=True).status_code == 404


@pytest.mark.parametrize(
    "value, expected",
    [
        ('=HYPERLINK("http://evil")', '\'=HYPERLINK("http://evil")'),
        ("+1+1", "'+1+1"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("-12.5", "-12.5"),
        ("Normal name", "Normal name"),
        (None, None),
        (3, 3),
    ],
)
def test_export_formula_escaping(value, expected):
    from art17.admin.base import escape_formula

    assert escape_formula(value) == expected


# (separate tests: the test app context, and so flask.g, is shared by the
# requests of a test)
def test_csp_allows_inline_scripts_in_flask_admin(app, client, setup, set_auth):
    # Flask-Admin's templates use inline event handlers
    resp = client.get("/admin/", expect_errors=True)
    scripts = resp.headers["Content-Security-Policy"].split(";")[1]
    assert "'unsafe-inline'" in scripts and "nonce-" not in scripts


def test_csp_allows_inline_scripts_with_ckeditor(app, client, setup, set_auth):
    # CKEditor 4's toolbar uses inline event handlers
    user = create_user("newuser", ["stakeholder"])
    force_login(client, user.fs_uniquifier)
    resp = client.get(COMMENTS_URL)  # the add comment form (CKEditor)
    scripts = resp.headers["Content-Security-Policy"].split(";")[1]
    assert "'unsafe-inline'" in scripts


@pytest.mark.parametrize(
    "url",
    [
        "/species/report/?period=6&group=x%00",
        "/species/summary/?period=6&subject=Canis%00lupus",
        "/species/report/?period=6&gr%00oup=x",
    ],
)
def test_nul_bytes_are_rejected(app, client, url):
    assert client.get(url, expect_errors=True).status_code == 400


def test_pages_are_not_cached(app, client, setup, set_auth):
    resp = client.get("/auth/login")
    assert resp.headers["Cache-Control"] == "no-store"
    assert "camera=()" in resp.headers["Permissions-Policy"]
    assert 'autocomplete="off"' in resp.html.find(id="password").decode()


@pytest.mark.parametrize(
    "url", ["/species/map", "/species/map/config.xml", "/habitats/map/config.xml"]
)
def test_flash_map_is_gone(app, client, url):
    assert client.get(url, expect_errors=True).status_code == 404
