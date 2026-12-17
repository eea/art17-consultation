"""Bad or missing query parameters give a 404 (not a 500), and a few helpers."""

import math

import pytest

from art17 import models
from art17.management.import_new_data import clean_data

from .conftest import create_user, force_login


@pytest.mark.parametrize("kind", ["species", "habitat"])
@pytest.mark.parametrize("period", ["", "abc"])
def test_comparison_needs_a_valid_period(app, client, kind, period):
    query = "subject=x&conclusion=range" + (f"&period={period}" if period else "")
    resp = client.get(f"/{kind}/progress/compare/?{query}", expect_errors=True)
    assert resp.status_code == 404


def test_habitat_progress_table_bad_period(app, client):
    resp = client.get("/habitat/progress/table/?period=abc", expect_errors=True)
    assert resp.status_code == 404


def test_habitat_progress_table(app, client):
    resp = client.get("/habitat/progress/table/?period=6&group=Forests")
    assert resp.status_code == 200


@pytest.mark.parametrize("group", ["Sclerophilus scrub", "Forests", "Unknown group"])
def test_habitat_report_2006_groups(app, client, set_auth, group):
    resp = client.get(
        "/habitat/report/", {"period": "1", "group": group, "country": "AT"}
    )
    assert resp.status_code == 200


@pytest.mark.parametrize("revision_id", ["", "abc"])
def test_datasheet_revision_needs_a_valid_id(app, client, set_auth, revision_id):
    admin = create_user("adminuser", ["admin"])
    force_login(client, admin.fs_uniquifier)
    resp = client.get(
        "/species/summary/datasheet/get_revision/",
        {"period": "6", "subject": "Canis lupus", "region": "", "revision_id": revision_id},
        expect_errors=True,
    )
    assert resp.status_code == 404


def test_clean_data_import_values():
    data = {
        "region": "BOR",  # text: left as it is
        "range_surface_area": "nan",  # float column
        "unknown_column": math.nan,  # not a column, but NaN
    }
    clean_data(models.EtcDataHabitattypeRegion, data)
    assert data == {"region": "BOR", "range_surface_area": None, "unknown_column": None}


@pytest.mark.parametrize(
    "value, code, expected",
    [
        ("45.5%FV 30%U2 24.5%XX", "FV", 45.5),
        ("45.5%FV 30%U2 24.5%XX", "U2", 30),
        ("5%U2", "U2", 5),
        ("12,5%XX", "XX", 5),  # only the digits right before the %
        ("FV", "FV", 0),
        ("%FV", "FV", 0),
        ("1" * 100000 + "x", "FV", 0),  # long values are fast
    ],
)
def test_percentage_of(value, code, expected):
    from art17.summary.views import percentage_of

    assert percentage_of(value, code) == expected


@pytest.mark.parametrize(
    "value, conclusion",
    [("80%FV 10%U1", "FV"), ("30%U2 70%FV", "U2"), ("30%XX", "XX"), ("50%U1", "U1"), ("", "XX")],
)
def test_colorate(value, conclusion):
    from art17.summary.views import CONCLUSION_CLASSES, colorate

    assert colorate(value) == CONCLUSION_CLASSES[conclusion]


def _cell_option(decision, user="someuser", method="1", overall="FV"):
    return {
        "decision": decision,
        "user_id": user,
        "method": method,
        "range": "",
        "overall": overall,
        "conclusion": "FV",
    }


def _merge(options, expert=False):
    from unittest.mock import patch

    from art17 import progress

    output = {"main_decision": "", "other_decisions": [], "method": "", "user_id": ""}
    with patch.object(progress, "user_is_expert", return_value=expert):
        for option in options:
            output = progress.merge_option(output, option, "range")
    return output


@pytest.mark.parametrize(
    "decisions, expert, main, others",
    [
        (["OK"], False, "OK", []),
        (["END", "OK"], False, "END", ["OK"]),
        (["NO", "OK"], False, "OK", ["NO"]),
        (["OK", "NO"], False, "OK", ["NO"]),
        (["NO"], False, "NO", []),
        ([None], False, "", []),
        ([None], True, "A", []),
        (["NO", "NO2"], True, "A", ["NO"]),
    ],
)
def test_progress_cell_main_decision(decisions, expert, main, others):
    output = _merge([_cell_option(d) for d in decisions], expert=expert)
    assert output["main_decision"] == main
    assert output["other_decisions"] == others


def test_progress_cell_keeps_mtx_of_another_user():
    options = [_cell_option("NO", user="a", overall="MTX"), _cell_option("NO2", user="b")]
    output = _merge(options, expert=True)
    assert output["user_id"] == "a"
    assert output["other_decisions"] == ["NO2"]
