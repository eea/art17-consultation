"""Small helpers of the views: map and factsheet URLs, the EU assessment user,
the qualifier fields of the manual forms."""

from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

from art17 import common, models
from art17.factsheet import remote_factsheet_url
from art17.forms import fill_size_and_qualifier
from art17.summary.views import percentage_of

MAP = "https://maps.example/viewer?x=1"


def _set_map_urls(dataset_id):
    dataset = models.db.session.get(models.Dataset, dataset_id)
    dataset.species_map_url = MAP
    dataset.sensitive_species_map_url = MAP + "&sensitive=1"
    dataset.habitat_map_url = MAP + "&habitats=1"
    models.db.session.commit()


@pytest.mark.parametrize(
    "dataset_id, category, region, sensitive, expected",
    [
        (6, "species", "ALP", False,
         MAP + "&url-filter=species;Canis lupus;filter;;region;ALP;filterZoom&zoom_to_selection=true"),
        (6, "habitat", "", False,
         MAP + "&habitats=1&url-filter=habitat;Canis lupus;filterZoom&zoom_to_selection=true"),
        (5, "species", "ALP", True, MAP + "&sensitive=1&speciescode=Canis lupus&region=ALP"),
        (5, "habitat", "", False, MAP + "&habitats=1&habitatcode=Canis lupus&region=%25"),
        (3, "species", "ALP", False, MAP + "&CodeReg=Canis lupusALP"),
        (3, "species", "", False, MAP + "&CCode=Canis lupus"),
    ],
)
def test_generate_map_url(app, dataset_id, category, region, sensitive, expected):
    _set_map_urls(dataset_id)
    url = common.generate_map_url(dataset_id, category, "Canis lupus", region, sensitive)
    assert url == expected


def test_generate_map_url_without_map(app):
    assert common.generate_map_url(6, "species", "Canis lupus", "") == ""
    with pytest.raises(RuntimeError):
        common.generate_map_url(6, "other", "Canis lupus", "")
    assert common.generate_map_url_2024("other", "x", "", MAP) == ""


def test_acting_user(app):
    from art17.auth import current_user

    with app.test_request_context():
        assert common.acting_user() is current_user
        with patch.object(common, "EU_ASSESSMENT_MODE", True):
            eu_user = common.acting_user()
            assert eu_user.id == common.EU_ASSESSMENT_USER_ID
            assert common.acting_user() is eu_user  # created only once


@pytest.mark.parametrize(
    "schema, response, expected",
    [
        ("2012", SimpleNamespace(status_code=200), "https://fs.example/2012.pdf"),
        ("2006", SimpleNamespace(status_code=200), "https://fs.example/2006.pdf"),
        ("2012", SimpleNamespace(status_code=404), None),
        ("2012", httpx.TimeoutException("slow"), None),
        ("2012", httpx.ConnectError("down"), None),
    ],
)
def test_remote_factsheet_url(app, schema, response, expected):
    app.config["FACTSHEETS_REMOTE_URL"] = "https://fs.example/"
    assessment = SimpleNamespace(remote_url_2012="2012.pdf", remote_url_2006="2006.pdf")
    dataset = SimpleNamespace(schema=schema)
    kwargs = {"side_effect": response} if isinstance(response, Exception) else {
        "return_value": response
    }
    with app.test_request_context(), patch("art17.factsheet.httpx.get", **kwargs):
        assert remote_factsheet_url(assessment, dataset) == expected


def test_remote_factsheet_url_not_available(app):
    with app.test_request_context():
        assert remote_factsheet_url(SimpleNamespace(), None) is None
        empty = SimpleNamespace(remote_url_2012="", remote_url_2006=None)
        assert remote_factsheet_url(empty, SimpleNamespace(schema="2012")) is None


@pytest.mark.parametrize(
    "stored, qualifier, size",
    [(">>12", ">>", "12"), (">5", ">", "5"), ("≈3", "≈", "3"), ("7", "", "7")],
)
def test_fill_size_and_qualifier(stored, qualifier, size):
    form = SimpleNamespace(
        area_size=SimpleNamespace(data=None), area_q=SimpleNamespace(data=None)
    )
    fill_size_and_qualifier(form, SimpleNamespace(area=stored), "area")
    assert (form.area_q.data, form.area_size.data) == (qualifier, size)


def test_fill_size_and_qualifier_empty():
    form = SimpleNamespace(
        area_size=SimpleNamespace(data="x"), area_q=SimpleNamespace(data="y")
    )
    fill_size_and_qualifier(form, SimpleNamespace(area=None), "area")
    assert (form.area_q.data, form.area_size.data) == ("y", "x")


def test_percentage_of_unreadable_number():
    assert percentage_of("1.2.3%FV", "FV") == 0
