"""The admin (Flask-Admin) views: only for admins, their exports (anonymized
by default, formulas escaped) and the custom filters."""

import csv
import io

import flask
import pytest

from art17 import models
from art17.admin.base import StakeholderFilter
from art17.admin.manual_assessments_comments import DeletedFilter

from .conftest import create_user, force_login
from .factories import (
    CommentFactory,
    HabitatCommentFactory,
    WikiTrailChangeFactory,
    WikiTrailFactory,
)


def admin_list_urls(app):
    return sorted(
        rule.rule
        for rule in app.url_map.iter_rules()
        if rule.endpoint.endswith(".index_view") and rule.rule != "/admin/"
    )


def login_admin(client):
    admin = create_user("adminuser", ["admin"])
    force_login(client, admin.fs_uniquifier)
    return admin


def csrf_token(page):
    # these forms ask for a CSRF token also when the tests turn it off
    return page.html.find("input", {"name": "csrf_token"})["value"]


def export_rows(client, url):
    resp = client.get(url)
    assert resp.status_code == 200
    return list(csv.reader(io.StringIO(resp.text)))


@pytest.fixture
def data(app):
    create_user("stake", ["stakeholder"], name="=HYPERLINK(1)")
    WikiTrailFactory()
    WikiTrailChangeFactory(id=1, editor="stake")
    WikiTrailChangeFactory(id=2, editor="other")
    CommentFactory(id=1, deleted=True)
    CommentFactory(id=2, deleted=None)
    HabitatCommentFactory()
    models.db.session.commit()


def test_admin_pages_are_not_found_for_others(app, client, set_auth):
    user = create_user("someone", ["assessor"])
    force_login(client, user.fs_uniquifier)
    assert client.get("/admin/", expect_errors=True).status_code == 404
    assert client.get("/admin/registereduser/", expect_errors=True).status_code == 404


def test_admin_pages(app, client, set_auth, data):
    login_admin(client)
    assert client.get("/admin/").status_code == 200
    urls = admin_list_urls(app)
    assert "/admin/comment/" in urls
    for url in urls:
        assert client.get(url).status_code == 200, url


def test_user_export_is_anonymized_and_escaped(app, client, set_auth, data):
    login_admin(client)
    rows = export_rows(client, "/admin/registereduser/export/csv/")
    header = rows[0]
    by_id = {row[header.index("Id")]: row for row in rows[1:]}
    # the user list view has no anonymized fields: the name is only escaped
    assert by_id["stake"][header.index("Name")] == "'=HYPERLINK(1)"


def test_wiki_trail_export_anonymization_toggle(app, client, set_auth, data):
    login_admin(client)
    url = "/admin/wikitrailchange/export/csv/"
    rows = export_rows(client, url)
    editors = [row[rows[0].index("Editor")] for row in rows[1:]]
    assert sorted(editors) == ["editor1", "editor2"]

    resp = client.post("/admin/wikitrailchange/toggle-anonymization/off")
    assert resp.status_code == 302
    rows = export_rows(client, url)
    editors = [row[rows[0].index("Editor")] for row in rows[1:]]
    assert sorted(editors) == ["other", "stake"]


def test_anonymized_alias_is_stable(app):
    from art17.admin.wiki_trail import WikiTrailChangeModelView

    view = WikiTrailChangeModelView(models.WikiTrailChange, models.db, endpoint="x")
    view._reset_export_anonymization()
    assert view._anonymized_field_alias("editor", "a") == "editor1"
    assert view._anonymized_field_alias("editor", "b") == "editor2"
    assert view._anonymized_field_alias("editor", "a") == "editor1"
    assert view._anonymized_field_alias("editor", None) == ""


def test_stakeholder_filter(app, data):
    flt = StakeholderFilter(models.WikiTrailChange.editor)
    query = models.WikiTrailChange.query
    assert [c.editor for c in flt.apply(query, "true")] == ["stake"]
    assert flt.apply(query, "false").count() == 2
    assert flt.operation() == "is"
    assert [value for value, _ in flt.get_options(None)] == ["true", "false"]


def test_deleted_filter(app, data):
    flt = DeletedFilter(models.Comment.deleted, "Deleted")
    query = models.Comment.query
    assert [c.id for c in flt.apply(query, "yes")] == [1]
    assert [c.id for c in flt.apply(query, "no")] == [2]
    assert flt.apply(query, "").count() == 2
    assert flt.operation() == "Deleted"

    class View:
        model = models.Comment

    assert [value for value, _ in flt.get_options(View)] == ["yes", "no"]


def test_species_type_ids_are_numbered_per_dataset(app, client, set_auth):
    login_admin(client)
    for name in ("Type A", "Type B"):
        resp = client.post(
            "/admin/etcdicspeciestype/new/",
            {"dataset_id": "6", "SpeciesType": name, "abbrev": name[-1]},
        )
        assert resp.status_code == 302, resp.text
    types = models.EtcDicSpeciesType.query.order_by(
        models.EtcDicSpeciesType.SpeciesTypeID
    ).all()
    assert [(t.SpeciesType, t.SpeciesTypeID) for t in types] == [
        ("Type A", 1),
        ("Type B", 2),
    ]


# --- the config page and the user details page ---


def test_config_page(app, client, set_auth):
    login_admin(client)
    page = client.get(flask.url_for("common.config"))
    resp = client.post(
        flask.url_for("common.config"),
        {
            "csrf_token": csrf_token(page),
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "admin_email": "admin@example.com",
            "default_dataset_id": "5",
            "default_public_dataset_id": "5",
        },
    )
    assert resp.status_code == 302
    config = models.Config.query.one()
    assert config.default_dataset_id == 5
    assert config.admin_email == "admin@example.com"
    assert config.latest_dataset_public_view_enabled is False


def test_config_page_is_for_admins(app, client, set_auth):
    resp = client.get(flask.url_for("common.config"), expect_errors=True)
    assert resp.status_code == 403


def test_change_details_needs_login(app, client, set_auth):
    resp = client.get(flask.url_for("common.change_details"))
    assert resp.status_code == 302


def test_change_details(app, client, set_auth):
    user = create_user("someone", ["assessor"])
    force_login(client, user.fs_uniquifier)
    page = client.get(flask.url_for("common.change_details"))
    resp = client.post(
        flask.url_for("common.change_details"),
        {
            "csrf_token": csrf_token(page),
            "institution": "EEA",
            "MS": "RO",
            "role": "stakeholder",
        },
    )
    assert resp.status_code == 200
    user = models.db.session.get(models.RegisteredUser, "someone")
    assert user.institution == "EEA"
    assert [role.name for role in user.roles] == ["stakeholder"]
