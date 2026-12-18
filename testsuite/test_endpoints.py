"""The JSON endpoints behind the filter selects, the population helpers of
the tables and the health check."""

from types import SimpleNamespace

import flask
import pytest
from werkzeug.test import Client

from art17 import common, models
from art17.health import HealthCheckMiddleware

from .factories import (
    EtcDataHabitattypeRegionFactory,
    EtcDataSpeciesRegionFactory,
    EtcDicBiogeoregFactory,
    EtcDicHdHabitat,
)


@pytest.fixture
def countries(app):
    models.db.session.add(
        models.DicCountryCode(code="RO", codeEU="RO", name="Romania", dataset_id=6)
    )
    EtcDataSpeciesRegionFactory(dataset_id=6)
    models.db.session.commit()


@pytest.mark.parametrize("kind", ["species", "habitat"])
def test_report_countries(app, client, countries, kind):
    resp = client.get(
        flask.url_for(f"report.{kind}-report-countries"), params={"period": 6}
    )
    assert resp.json == [["", "-"], ["RO", "Romania"]]


@pytest.mark.parametrize("kind", ["species", "habitat"])
def test_report_regions(app, client, countries, kind):
    resp = client.get(
        flask.url_for(f"report.{kind}-report-regions"),
        params={"period": 6, "country": "RO"},
    )
    assert resp.json[0] == ["", "All bioregions"]


@pytest.mark.parametrize("kind", ["species", "habitat"])
@pytest.mark.parametrize(
    "endpoint, params, status",
    [
        ("regions", {"period": "x", "country": "RO"}, 404),
        ("regions", {"period": 6}, 400),
        ("countries", {"period": "x"}, 404),
    ],
)
def test_report_bad_requests(app, client, kind, endpoint, params, status):
    resp = client.get(
        flask.url_for(f"report.{kind}-report-{endpoint}"),
        params=params,
        expect_errors=True,
    )
    assert resp.status_code == status


@pytest.mark.parametrize(
    "endpoint, params",
    [
        ("common.species-groups", {"period": 6}),
        ("common.habitat-groups", {"period": 6}),
        ("common.habitat-groups", {"period": 6, "table_view": 1}),
    ],
)
def test_groups(app, client, endpoint, params):
    resp = client.get(flask.url_for(endpoint), params=params)
    assert resp.json in ([["", "-"]], [])  # no data: only the blank option


@pytest.mark.parametrize("endpoint", ["common.species-groups", "common.habitat-groups"])
def test_groups_bad_period(app, client, endpoint):
    resp = client.get(flask.url_for(endpoint), params={"period": "x"}, expect_errors=True)
    assert resp.status_code == 400


def test_habitat_subjects_2007_2012bis(app):
    """2007-2012bis (id 4): only the habitats reported in one of its regions."""
    from art17.mixins import HabitatMixin

    EtcDicBiogeoregFactory(dataset_id=4, reg_code="ALP")
    EtcDicHdHabitat(dataset_id=4, habcode=1110)
    EtcDicHdHabitat(dataset_id=4, habcode=1120, name="Posidonia beds")
    EtcDataHabitattypeRegionFactory(dataset_id=4, habitatcode=1110, region="ALP")
    models.db.session.commit()
    subjects = HabitatMixin.get_subjects(4, "coastal habitats")
    assert [code for code, _ in subjects] == ["", "1110"]


def test_ping(app, client):
    assert client.get("/_ping").text == "hello world: 1"


def _row(**values):
    fields = (
        "population_minimum_size population_maximum_size filled_population "
        "population_size_unit population_change_reason population_units_agreed "
        "population_units_other complementary_favourable_population_q "
        "complementary_favourable_population "
        "filled_complementary_favourable_population"
    ).split()
    return SimpleNamespace(**{**dict.fromkeys(fields), **values})


@pytest.mark.parametrize(
    "values, expected",
    [
        ({}, "N/A N/A"),
        (
            {
                "population_minimum_size": 10,
                "population_maximum_size": 20,
                "population_size_unit": "i",
            },
            "10 - 20 i",
        ),
        (
            {
                "population_minimum_size": 10,
                "population_maximum_size": 20,
                "filled_population": "Min",
                "population_size_unit": "p",
            },
            "(10) - 20 p",
        ),
        (
            {
                "population_minimum_size": 10,
                "population_maximum_size": 20,
                "filled_population": "Max",
                "population_size_unit": "p",
            },
            "10 - (20) p",
        ),
    ],
)
def test_population_size_unit(values, expected):
    assert common.population_size_unit(_row(**values)) == expected


@pytest.mark.parametrize(
    "schema, first_line",
    [
        ("2006", "Reason for change: N/A"),
        ("2012", "Reason for change if current value is different than in 2007: x"),
        ("2018", "x"),
    ],
)
def test_population_size_unit_title(schema, first_line):
    row = _row(population_change_reason="x" if schema != "2006" else None)
    title = common.population_size_unit_title(row, schema)
    assert title.split("\n")[0] == first_line
    assert len(title.split("\n")) == 3


@pytest.mark.parametrize(
    "values, expected",
    [
        ({}, "N/A"),
        ({"complementary_favourable_population_q": "≈"}, "≈"),
        (
            {
                "complementary_favourable_population_q": ">",
                "complementary_favourable_population": 5,
                "filled_complementary_favourable_population": "Y",
            },
            ">(5)",
        ),
    ],
)
def test_population_ref(values, expected):
    assert common.population_ref(_row(**values)) == expected


def test_health_check():
    def app(environ, start_response):
        start_response("204 No Content", [])
        return [b""]

    client = Client(HealthCheckMiddleware(app))
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.data == b"ok"
    assert resp.headers["Cache-Control"] == "no-store"
    assert client.get("/other").status_code == 204
