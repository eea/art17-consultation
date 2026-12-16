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
