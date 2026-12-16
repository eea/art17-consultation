from datetime import date, timedelta

import pytest

from art17 import models

from . import factories
from .conftest import create_user, force_login, get_request_params


def setup_common():
    dataset_2018 = models.Dataset.query.filter_by(schema="2018").first()
    dataset_2024 = models.Dataset.query.filter_by(schema="2024").first()
    factories.EtcDicBiogeoregFactory(dataset_id=dataset_2024.id)
    factories.EtcDataSpeciesRegionFactory(
        speciescode="1111",
        assessment_speciesname="Canis lupus",
        dataset_id=dataset_2024.id,
    )
    factories.EtcDicMethodFactory(order=4, method="2GD", dataset_id=dataset_2024.id)
    factories.EtcDicConclusionFactory(dataset_id=dataset_2024.id)

    factories.EtcDataHabitattypeRegionFactory(habitatcode=1110)
    factories.EtcDicHdHabitat()
    lu_habitat = models.LuHabitatManual2007(
        dataset_id=dataset_2024.id,
        subject="1110",
        region="ALP",
        conclusion_assessment_prev="FV",
        conclusion_assessment_trend_prev="FV",
        backcasted_2007="FV",
    )
    lu_species = models.LuSpeciesManual2007(
        dataset_id=dataset_2024.id,
        subject="Canis lupus",
        region="ALP",
        conclusion_assessment_prev="FV",
        conclusion_assessment_trend_prev="FV",
        backcasted_2007="FV",
    )
    models.db.session.add(lu_habitat)
    models.db.session.add(lu_species)
    models.db.session.commit()
    return dataset_2018, dataset_2024


@pytest.fixture
def setup_add(app):
    dataset_2018, dataset_2024 = setup_common()
    factories.EtcDataSpeciesRegionFactory(
        speciescode="1111",
        assessment_speciesname="Canis lupus",
        eu_country_code="FR",
        country="FR",
        dataset_id=dataset_2024.id,
    )
    factories.EtcDataHabitattypeRegionFactory(
        habitatcode=1110,
        eu_country_code="FR",
        country="FR",
    )
    models.db.session.commit()


@pytest.fixture
def setup_edit(app):
    dataset_2018, dataset_2024 = setup_common()
    factories.SpeciesManualAssessmentFactory(
        region="ALP", dataset_id=dataset_2024.id, MS="EU27"
    )
    factories.SpeciesManualAssessmentFactory(
        region="ALP", dataset_id=dataset_2018.id, MS="EU28"
    )
    factories.HabitattypesManualAssessmentsFactory(region="ALP")
    models.db.session.commit()


@pytest.fixture
def setup_decision(app):
    dataset_2018, dataset_2024 = setup_common()
    factories.SpeciesManualAssessmentFactory(
        region="ALP", dataset_id=dataset_2024.id, MS="EU27"
    )
    factories.HabitattypesManualAssessmentsFactory(region="ALP")
    factories.SpeciesManualAssessmentFactory(
        decision="OK", dataset_id=dataset_2024.id, MS="EU27"
    )
    factories.HabitattypesManualAssessmentsFactory(decision="OK")
    factories.EtcDicDecisionFactory(dataset_id=dataset_2024.id)
    factories.EtcDicDecisionFactory(decision="OK", dataset_id=dataset_2024.id)
    factories.EtcDicDecisionFactory(decision="OK?", dataset_id=dataset_2024.id)
    models.db.session.commit()


@pytest.fixture
def setup_autofill(app):
    dataset_2018, dataset_2024 = setup_common()
    factories.EtcDataSpeciesAutomaticAssessmentFactory(
        assessment_speciesname="Canis lupus",
        region="ALP",
        assessment_method="2GD",
        range_surface_area=100,
        conclusion_assessment_prev="FV",
        conclusion_range="FV",
        dataset_id=dataset_2024.id,
    )
    factories.EtcDataHabitattypeAutomaticAssessmentFactory(
        habitatcode="1110",
        region="ALP",
        assessment_method="2GD",
        range_surface_area=100,
        conclusion_assessment_prev="FV",
        conclusion_range="FV",
    )
    factories.SpeciesManualAssessmentFactory(
        region="ALP",
        range_surface_area=100,
        conclusion_assessment_prev="FV",
        method_range="2GD",
        conclusion_range="FV",
        MS="EU27",
        dataset_id=dataset_2024.id,
    )
    factories.HabitattypesManualAssessmentsFactory(
        region="ALP",
        range_surface_area=100,
        conclusion_assessment_prev="FV",
        method_range="2GD",
        conclusion_range="FV",
    )
    models.db.session.commit()


@pytest.mark.parametrize(
    "request_args, post_params, user, roles, expect_errors, status_code, "
    "search_text",
    # Species
    # STK editing his own conclusion
    [
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "MS": "AT",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "update",
            },
            "someuser",
            ["stakeholder"],
            False,
            302,
            "Conclusion edited successfully",
        ),
        # Editing inexistent conclusion
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "otheruser",
                    "edit_region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "MS": "AT",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "update",
            },
            "otheruser",
            ["stakeholder"],
            True,
            404,
            "",
        ),
        # STK editing another user's conclusion
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "MS": "AT",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "update",
            },
            "otheruser",
            ["stakeholder"],
            True,
            403,
            "",
        ),
        # Assessor editing his own conclusion
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "update",
            },
            "someuser",
            ["assessor"],
            True,  # assessors cannot edit during the consultation
            403,
            "",
        ),
        # Assessor editing another user's conclusion - Ref fields
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            {
                "method_population": "2GD",
                "complementary_favourable_range": "100",
                "conclusion_population": "FV",
            },
            "otheruser",
            ["assessor"],
            True,  # assessors cannot edit during the consultation
            403,
            "",
        ),
        # Assessor editing another user's conclusion - non-ref fields
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            {
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "update",
            },
            "otheruser",
            ["assessor"],
            True,  # assessors cannot edit during the consultation
            403,
            "",
        ),
        # # Habitat
        # # STK editing his own conclusion
        # (
        #     [
        #         "/habitat/summary/",
        #         {
        #             "period": 6,
        #             "group": "coastal habitats",
        #             "subject": "1110",
        #             "region": "ALP",
        #             "action": "edit",
        #             "edit_user": "someuser",
        #             "edit_region": "ALP",
        #         },
        #     ],
        #     {
        #         "region": "ALP",
        #         "MS": "AT",
        #         "method_area": "2GD",
        #         "conclusion_area": "FV",
        #         "submit": "update",
        #     },
        #     "someuser",
        #     ["stakeholder"],
        #     False,
        #     302,
        #     "Conclusion edited successfully",
        # ),
        #     # # Editing inexistent conclusion
        #     (
        #         [
        #             "/habitat/summary/",
        #             {
        #                 "period": 6,
        #                 "group": "coastal habitats",
        #                 "subject": "1110",
        #                 "region": "ALP",
        #                 "action": "edit",
        #                 "edit_user": "otheruser",
        #                 "edit_region": "ALP",
        #             },
        #         ],
        #         {
        #             "region": "ALP",
        #             "MS": "AT",
        #             "method_area": "2GD",
        #             "conclusion_area": "FV",
        #             "submit": "update",
        #         },
        #         "otheruser",
        #         ["stakeholder"],
        #         True,
        #         404,
        #         "",
        #     ),
        #     # # STK editing another user's conclusion
        #     (
        #         [
        #             "/habitat/summary/",
        #             {
        #                 "period": 6,
        #                 "group": "coastal habitats",
        #                 "subject": "1110",
        #                 "region": "ALP",
        #                 "action": "edit",
        #                 "edit_user": "someuser",
        #                 "edit_region": "ALP",
        #             },
        #         ],
        #         {
        #             "region": "ALP",
        #             "MS": "AT",
        #             "method_area": "2GD",
        #             "conclusion_area": "FV",
        #             "submit": "update",
        #         },
        #         "otheruser",
        #         ["stakeholder"],
        #         True,
        #         403,
        #         "",
        #     ),
        #     # # Assessor editing his own conclusion
        #     (
        #         [
        #             "/habitat/summary/",
        #             {
        #                 "period": 6,
        #                 "group": "coastal habitats",
        #                 "subject": "1110",
        #                 "region": "ALP",
        #                 "action": "edit",
        #                 "edit_user": "someuser",
        #                 "edit_region": "ALP",
        #             },
        #         ],
        #         {
        #             "method_area": "2GD",
        #             "conclusion_area": "FV",
        #             "submit": "update",
        #         },
        #         "someuser",
        #         ["assessor"],
        #         False,
        #         302,
        #         "Conclusion edited successfully",
        #     ),
        #     # # Assessor editing another user's conclusion - Ref fields
        #     (
        #         [
        #             "/habitat/summary/",
        #             {
        #                 "period": 6,
        #                 "group": "coastal habitats",
        #                 "subject": "1110",
        #                 "region": "ALP",
        #                 "action": "edit",
        #                 "edit_user": "someuser",
        #                 "edit_region": "ALP",
        #             },
        #         ],
        #         {"complementary_favourable_range": "100", "submit": "update"},
        #         "otheruser",
        #         ["assessor"],
        #         False,
        #         302,
        #         "Conclusion edited successfully",
        #     ),
        #     # # Assessor editing another user's conclusion - non-ref fields
        #     (
        #         [
        #             "/habitat/summary/",
        #             {
        #                 "period": 6,
        #                 "group": "coastal habitats",
        #                 "subject": "1110",
        #                 "region": "ALP",
        #                 "action": "edit",
        #                 "edit_user": "someuser",
        #                 "edit_region": "ALP",
        #             },
        #         ],
        #         {
        #             "method_population": "2GD",
        #             "conclusion_population": "FV",
        #             "submit": "update",
        #         },
        #         "otheruser",
        #         ["assessor"],
        #         False,
        #         302,
        #         "Conclusion edited successfully",
        #     ),
    ],
)
def test_edit_conclusion(
    app,
    client,
    set_auth,
    setup_edit,
    request_args,
    post_params,
    user,
    roles,
    expect_errors,
    status_code,
    search_text,
):
    user_obj = create_user(user, roles)
    force_login(client, user_obj.fs_uniquifier)
    print(request_args, post_params)
    resp = client.post(
        *get_request_params("post", request_args, post_params),
        expect_errors=expect_errors
    )

    assert resp.status_code == status_code

    if resp.status_code == 302:
        resp = resp.follow()

    if search_text:
        assert search_text in resp.html.text


@pytest.mark.parametrize(
    "request_args, user",
    # Species
    # Add conclusion
    [
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                },
            ],
            "newuser",
        ),
        # Edit conclusion
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "action": "edit",
                    "edit_user": "someuser",
                    "edit_region": "ALP",
                },
            ],
            "someuser",
        ),
        # # Habitat
        # (
        #     [
        #         "/habitat/summary/",
        #         {
        #             "period": 5,
        #             "group": "coastal habitats",
        #             "subject": "1110",
        #             "region": "ALP",
        #         },
        #     ],
        #     "newuser",
        # ),
        # (
        #     [
        #         "/habitat/summary/",
        #         {
        #             "period": 5,
        #             "group": "coastal habitats",
        #             "subject": "1110",
        #             "region": "ALP",
        #             "action": "edit",
        #             "edit_user": "someuser",
        #             "edit_region": "ALP",
        #         },
        #     ],
        #     "someuser",
        # ),
    ],
)
def test_autofill_conclusion_form(
    app, client, set_auth, setup_autofill, request_args, user
):
    user_obj = create_user(user, ["stakeholder"])
    force_login(client, user_obj.fs_uniquifier)

    resp = client.get(*get_request_params("get", request_args))
    form = resp.context["manual_form"]
    if user == "newuser":
        assert form.conclusion_assessment_prev.data == ""
    else:
        assert form.conclusion_assessment_prev.data == "FV"


@pytest.mark.parametrize(
    "request_args, post_params, user, MS, roles, model_cls",
    # Species
    [
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "MS": "AT",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "add",
            },
            "stkuser",
            "FR",
            ["stakeholder"],
            models.SpeciesManualAssessment,
        ),
        # # Habitat
        # (
        #     [
        #         "/habitat/summary/",
        #         {
        #             "period": 5,
        #             "group": "coastal habitats",
        #             "subject": "1110",
        #             "region": "ALP",
        #         },
        #     ],
        #     {
        #         "region": "ALP",
        #         "MS": "AT",
        #         "method_range": "2GD",
        #         "conclusion_range": "FV",
        #         "submit": "add",
        #     },
        #     "stkuser",
        #     "FR",
        #     ["stakeholder"],
        #     models.HabitattypesManualAssessment,
        # ),
    ],
)
def test_add_conclusion_stk(
    app,
    client,
    set_auth,
    setup_add,
    request_args,
    post_params,
    user,
    MS,
    roles,
    model_cls,
):
    user = create_user(user, roles, ms=MS)
    force_login(client, user.fs_uniquifier)

    resp = client.post(*get_request_params("post", request_args, post_params))

    assert resp.status_code == 200

    post_params.pop("submit", None)
    manual_ass = model_cls.query.filter_by(**post_params).one()
    assert manual_ass.MS == post_params["MS"]


@pytest.mark.parametrize(
    "request_args, post_params, user, MS, roles, model_cls",
    # Species
    [
        (
            [
                "/species/summary/",
                {
                    "period": 6,
                    "group": "Mammals",
                    "subject": "Canis lupus",
                    "region": "ALP",
                },
            ],
            {
                "region": "ALP",
                "method_population": "2GD",
                "conclusion_population": "FV",
                "submit": "add",
                "MS": "EU27",
            },
            "assessoruser",
            "FR",
            ["assessor"],
            models.SpeciesManualAssessment,
        ),
        # # Habitat
        # (
        #     [
        #         "/habitat/summary/",
        #         {
        #             "period": 5,
        #             "group": "coastal habitats",
        #             "subject": "1110",
        #             "region": "ALP",
        #         },
        #     ],
        #     {
        #         "region": "ALP",
        #         "method_range": "2GD",
        #         "conclusion_range": "FV",
        #         "submit": "add",
        #         "MS": "EU27",
        #     },
        #     "assessoruser",
        #     "FR",
        #     ["assessor"],
        #     models.HabitattypesManualAssessment,
        # ),
    ],
)
def test_add_conclusion_assessor(
    app,
    client,
    set_auth,
    setup_add,
    request_args,
    post_params,
    user,
    MS,
    roles,
    model_cls,
):
    # Assessors cannot add assessments (docs/user/source/conclusions.rst)
    user_obj = create_user(user, roles, ms=MS)
    force_login(client, user_obj.fs_uniquifier)

    resp = client.post(
        *get_request_params("post", request_args, post_params), expect_errors=True
    )
    assert resp.status_code == 403

    post_params.pop("submit", None)
    assert model_cls.query.filter_by(**post_params).count() == 0


def test_assessor_edits_after_consultation(app, client, set_auth, setup_edit):
    # outside the consultation, assessors edit other users' assessments
    config = models.Config.query.one()
    config.start_date = date.today() - timedelta(days=10)
    config.end_date = date.today() - timedelta(days=1)
    models.db.session.commit()
    create_user("someuser", ["stakeholder"])
    user_obj = create_user("otheruser", ["assessor"])
    force_login(client, user_obj.fs_uniquifier)

    request_args = [
        "/species/summary/",
        {
            "period": 6,
            "group": "Mammals",
            "subject": "Canis lupus",
            "region": "ALP",
            "action": "edit",
            "edit_user": "someuser",
            "edit_region": "ALP",
        },
    ]
    post_params = {
        "method_population": "2GD",
        "conclusion_population": "FV",
        "submit": "update",
    }
    resp = client.post(*get_request_params("post", request_args, post_params))
    assert resp.status_code == 302
    assert "Conclusion edited successfully" in resp.follow().html.text


@pytest.mark.parametrize(
    "request_args, user, status_code, expect_errors, model_cls",
    # Species
    # Inexistent record
    [
        (
            [
                "/species/conc/delete/",
                {
                    "period": 6,
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "delete_region": "ALP",
                    "delete_user": "someuser",
                    "delete_ms": "FR",
                },
            ],
            "someuser",
            404,
            True,
            None,
        ),
        # Anonymous user
        (
            [
                "/species/conc/delete/",
                {
                    "period": 6,
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "delete_region": "ALP",
                    "delete_user": "someuser",
                    "delete_ms": "EU27",
                },
            ],
            "",
            403,
            True,
            None,
        ),
        # Trying to delete another user's conclusion
        (
            [
                "/species/conc/delete/",
                {
                    "period": 6,
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "delete_region": "ALP",
                    "delete_user": "someuser",
                    "delete_ms": "EU27",
                },
            ],
            "otheruser",
            403,
            True,
            None,
        ),
        # Successfully deleting its own conclusion - cannot for a read-only period
        (
            [
                "/species/conc/delete/",
                {
                    "period": 5,
                    "subject": "Canis lupus",
                    "region": "ALP",
                    "delete_region": "ALP",
                    "delete_user": "someuser",
                    "delete_ms": "EU28",
                },
            ],
            "someuser",
            403,
            True,
            None,
        ),
        # # Habitat
        # # Inexistent record
        # (
        #     [
        #         "/habitat/conc/delete/",
        #         {
        #             "period": 5,
        #             "subject": "1110",
        #             "region": "ALP",
        #             "delete_region": "ALP",
        #             "delete_user": "someuser",
        #             "delete_ms": "FR",
        #         },
        #     ],
        #     "someuser",
        #     404,
        #     True,
        #     None,
        # ),
        # # Anonymous user
        # (
        #     [
        #         "/habitat/conc/delete/",
        #         {
        #             "period": 5,
        #             "subject": "1110",
        #             "region": "ALP",
        #             "delete_region": "ALP",
        #             "delete_user": "someuser",
        #             "delete_ms": "EU27",
        #         },
        #     ],
        #     "",
        #     403,
        #     True,
        #     None,
        # ),
        # # Trying to delete another user's conclusion
        # (
        #     [
        #         "/habitat/conc/delete/",
        #         {
        #             "period": 5,
        #             "subject": "1110",
        #             "region": "ALP",
        #             "delete_region": "ALP",
        #             "delete_user": "someuser",
        #             "delete_ms": "EU27",
        #         },
        #     ],
        #     "otheruser",
        #     403,
        #     True,
        #     None,
        # ),
        # # Successfully deleting its own conclusion - cannot for a read-only period
        # (
        #     [
        #         "/habitat/conc/delete/",
        #         {
        #             "period": 5,
        #             "subject": "1110",
        #             "region": "ALP",
        #             "delete_region": "ALP",
        #             "delete_user": "someuser",
        #             "delete_ms": "EU27",
        #         },
        #     ],
        #     "someuser",
        #     403,
        #     True,
        #     None,
        # ),
    ],
)
def test_delete_conclusion(
    app,
    client,
    set_auth,
    setup_edit,
    request_args,
    user,
    status_code,
    expect_errors,
    model_cls,
):
    if user:
        user_obj = create_user(user)
        force_login(client, user_obj.fs_uniquifier)

    args = dict(request_args[1])
    # deleting is a POST (CSRF token), a link cannot delete an assessment
    resp = client.get(*get_request_params("get", list(request_args)), expect_errors=True)
    assert resp.status_code == 405
    resp = client.post(
        *get_request_params("post", [request_args[0], args], {}),
        expect_errors=expect_errors,
    )

    assert resp.status_code == status_code

    if model_cls:
        records = model_cls.query.filter_by(
            dataset_id=args["period"],
            subject=args["subject"],
            region=args["delete_region"],
            user_id=args["delete_user"],
            MS=args["delete_ms"],
        ).all()

        assert len(records) == 1
        assert records[0].deleted == 1


@pytest.mark.parametrize(
    "request_args, post_params, user, roles, expect_errors, status_code, "
    "success, message",
    # Species
    # Assessor successfully updating decision
    [
        (
            [
                "/species/conc/update/6/Canis lupus/ALP/someuser/",
                {"ms": "EU27"},
            ],
            {"decision": "CO"},
            "testuser",
            ["assessor"],
            False,
            200,
            True,
            "",
        ),
        # ADM successfully updating decision
        (
            [
                "/species/conc/update/6/Canis lupus/ALP/someuser/",
                {"ms": "EU27"},
            ],
            {"decision": "CO"},
            "testuser",
            ["admin"],
            False,
            200,
            True,
            "",
        ),
        # Assessor changing a final decision (OK) into another final decision (OK)
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "EU27"},
            ],
            {"decision": "OK"},
            "testuser",
            ["assessor"],
            False,
            200,
            False,
            "Another final decision already exists",
        ),
        # Assessor selecting invalid decision
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "EU27"},
            ],
            {"decision": "WTF"},
            "testuser",
            ["assessor"],
            False,
            200,
            False,
            "'WTF' is not a valid decision.",
        ),
        # Assessor selecting 'OK?' decision
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "EU27"},
            ],
            {"decision": "OK?"},
            "testuser",
            ["assessor"],
            False,
            200,
            False,
            "You are not allowed to select 'OK?'Please select another value.",
        ),
        # Assessor updating decision - inexistent assessment
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "RAND"},
            ],
            {"decision": "CO"},
            "testuser",
            ["assessor"],
            True,
            404,
            "",
            "",
        ),
        # No decision sent in request
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "EU27"},
            ],
            {},
            "testuser",
            ["assessor"],
            True,
            401,
            "",
            "",
        ),
        # STK trying to update decision
        (
            [
                "/species/conc/update/6/Canis lupus/BOR/someuser/",
                {"ms": "EU27"},
            ],
            {},
            "testuser",
            ["stakeholder"],
            True,
            403,
            "",
            "",
        ),
        # # Habitat
        # # Assessor successfully updating decision
        # (
        #     ["/habitat/conc/update/5/1110/ALP/someuser/", {"ms": "EU27"}],
        #     {"decision": "CO"},
        #     "testuser",
        #     ["assessor"],
        #     False,
        #     200,
        #     True,
        #     "",
        # ),
        # # ADM successfully updating decision
        # (
        #     ["/habitat/conc/update/5/1110/ALP/someuser/", {"ms": "EU27"}],
        #     {"decision": "CO"},
        #     "testuser",
        #     ["admin"],
        #     False,
        #     200,
        #     True,
        #     "",
        # ),
        # # Assessor changing a final decision (OK) into another final decision (OK)
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "EU27"}],
        #     {"decision": "OK"},
        #     "testuser",
        #     ["assessor"],
        #     False,
        #     200,
        #     False,
        #     "Another final decision already exists",
        # ),
        # # Assessor selecting invalid decision
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "EU27"}],
        #     {"decision": "WTF"},
        #     "testuser",
        #     ["assessor"],
        #     False,
        #     200,
        #     False,
        #     "'WTF' is not a valid decision.",
        # ),
        # # Assessor selecting 'OK?' decision
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "EU27"}],
        #     {"decision": "OK?"},
        #     "testuser",
        #     ["assessor"],
        #     False,
        #     200,
        #     False,
        #     "You are not allowed to select 'OK?'Please select another value.",
        # ),
        # # Assessor updating decision - inexistent assessment
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "RAND"}],
        #     {"decision": "CO"},
        #     "testuser",
        #     ["assessor"],
        #     True,
        #     404,
        #     "",
        #     "",
        # ),
        # # No decision sent in request
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "EU27"}],
        #     {},
        #     "testuser",
        #     ["assessor"],
        #     True,
        #     401,
        #     "",
        #     "",
        # ),
        # # STK trying to update decision
        # (
        #     ["/habitat/conc/update/5/1110/MATL/someuser/", {"ms": "EU27"}],
        #     {},
        #     "testuser",
        #     ["stakeholder"],
        #     True,
        #     403,
        #     "",
        #     "",
        # ),
    ],
)
def test_update_decision(
    app,
    client,
    set_auth,
    setup_decision,
    request_args,
    post_params,
    user,
    roles,
    expect_errors,
    status_code,
    success,
    message,
):
    user_obj = create_user(user, roles)
    force_login(client, user_obj.fs_uniquifier)
    resp = client.post(
        *get_request_params("post", request_args, post_params),
        expect_errors=expect_errors
    )

    assert resp.status_code == status_code
    if status_code == 200:
        assert resp.json["success"] == success
        assert resp.json.get("error", "") == message


def test_edit_does_not_move_the_assessment(app, client, set_auth, setup_edit):
    # the region of the edit form is a hidden field: a changed value is ignored
    config = models.Config.query.one()
    config.start_date = date.today() - timedelta(days=10)
    config.end_date = date.today() - timedelta(days=1)
    models.db.session.commit()
    create_user("someuser", ["stakeholder"])
    user_obj = create_user("otheruser", ["assessor"])
    force_login(client, user_obj.fs_uniquifier)

    request_args = [
        "/species/summary/",
        {
            "period": 6,
            "group": "Mammals",
            "subject": "Canis lupus",
            "region": "ALP",
            "action": "edit",
            "edit_user": "someuser",
            "edit_region": "ALP",
        },
    ]
    post_params = {
        "region": "CON",
        "method_population": "2GD",
        "conclusion_population": "FV",
        "submit": "update",
    }
    resp = client.post(*get_request_params("post", request_args, post_params))
    assert resp.status_code == 302
    record = models.SpeciesManualAssessment.query.filter_by(
        dataset_id=6, user_id="someuser"
    ).one()
    assert record.region == "ALP"
    assert record.conclusion_population == "FV"
