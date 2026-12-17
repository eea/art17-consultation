"""The flask commands (user, role, dataset, factsheet) and the PDF renderer
behind the factsheet commands."""

import os

from mock import patch

from art17 import factsheet, models
from art17.pdf import PdfRenderer
from testsuite.conftest import create_user
from testsuite.factories import EtcDataSpeciesRegionFactory


def _run(app, *args, **kwargs):
    return app.test_cli_runner().invoke(args=list(args), **kwargs)


# --- user and role ---


def test_user_commands(app):
    create_user("foo", ["admin"], name="Foo")

    assert "foo <foo@example.com>" in _run(app, "user", "ls").output

    output = _run(app, "user", "info", "foo").output
    assert "name: Foo" in output
    assert "roles: ['admin']" in output

    assert "user foo has been deactivated" in _run(app, "user", "deactivate", "foo").output
    assert not models.db.session.get(models.RegisteredUser, "foo").active

    assert "user foo has been activated" in _run(app, "user", "activate", "foo").output
    assert models.db.session.get(models.RegisteredUser, "foo").active


def test_user_remove(app):
    create_user("foo")
    _run(app, "user", "remove", "foo")
    assert models.db.session.get(models.RegisteredUser, "foo") is None


def test_user_reset_password(app, set_auth):
    create_user("foo")
    with patch("getpass.getpass", return_value="n3w-p455w4rd"):
        result = _run(app, "user", "reset-password", "foo")
    assert "password for foo has been changed" in result.output
    user = models.db.session.get(models.RegisteredUser, "foo")
    assert user.password.startswith("$argon2")


def test_user_reset_password_refuses_eionet_users(app):
    user = create_user("foo")
    user.is_ldap = True
    models.db.session.commit()
    result = _run(app, "user", "reset-password", "foo")
    assert "Can't change password for EIONET users" in result.output


def test_role_commands(app):
    create_user("foo", ["assessor"])
    assert "assessor: Assessor" in _run(app, "role", "ls").output
    assert "foo <foo@example.com>" in _run(app, "role", "members", "assessor").output
    assert "No such role nope" in _run(app, "role", "members", "nope").output


# --- dataset ---


def test_dataset_ls(app):
    output = _run(app, "dataset", "ls").output
    assert "5: 2013-2018" in output
    assert "6: 2019-2024" in output


def test_dataset_rm(app):
    EtcDataSpeciesRegionFactory(dataset_id=6)
    EtcDataSpeciesRegionFactory(dataset_id=5)
    models.db.session.commit()

    # asks first
    result = _run(app, "dataset", "rm", "6", input="n\n")
    assert result.exit_code != 0
    assert models.db.session.get(models.Dataset, 6) is not None

    result = _run(app, "dataset", "rm", "6", "--yes")
    assert result.exit_code == 0, result.output
    models.db.session.expire_all()
    assert models.db.session.get(models.Dataset, 6) is None
    rows = models.EtcDataSpeciesRegion.query.all()
    assert [r.dataset_id for r in rows] == [5]


def test_dataset_rm_unknown(app):
    assert "No such dataset" in _run(app, "dataset", "rm", "42", "--yes").output


# --- factsheet ---


def test_factsheet_commands(app):
    with patch.object(factsheet, "_get_pdf") as get_pdf:
        assert _run(app, "factsheet", "species", "1001", "1").exit_code == 0
        get_pdf.assert_called_with("1001", "1", factsheet.SpeciesFactSheet)
        assert _run(app, "factsheet", "habitat", "1110", "1").exit_code == 0
        get_pdf.assert_called_with("1110", "1", factsheet.HabitatFactSheet)


def test_factsheet_genall(app):
    class Item:
        def __init__(self, subject):
            self.subject = subject

    with patch.object(factsheet, "_get_pdf") as get_pdf, patch.object(
        factsheet.SpeciesFactSheet, "get_all", return_value=[Item("1001")]
    ), patch.object(factsheet.HabitatFactSheet, "get_all", return_value=[Item("1110")]):
        result = _run(app, "factsheet", "genall", "1")
    assert "Done" in result.output
    assert [c.args for c in get_pdf.call_args_list] == [
        ("1001", "1", factsheet.SpeciesFactSheet),
        ("1110", "1", factsheet.HabitatFactSheet),
    ]


def test_pdf_renderer(app, tmp_path):
    """The HTML is written to a file and given to wkhtmltopdf (faked here),
    the PDF is read back and both files are removed."""
    app.config["PDF_DESTINATION"] = str(tmp_path)
    seen = {}

    def fake_wkhtmltopdf(command, **kwargs):
        with open(command[-2], encoding="utf-8") as f:
            seen["html"] = f.read()
        with open(command[-1], "wb") as f:
            f.write(b"%PDF-1.4 fake")

    with app.test_request_context(), patch(
        "art17.pdf.subprocess.check_call", side_effect=fake_wkhtmltopdf
    ):
        renderer = PdfRenderer(
            "factsheet/common/footer.html", height="11.693in", width="8.268in", title="T"
        )
        pdf = renderer.as_attachement()
        assert pdf.read() == b"%PDF-1.4 fake"
        pdf.close()
    assert seen["html"]
    assert os.listdir(tmp_path) == []
