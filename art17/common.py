# -*- coding: utf-8 -*-
from datetime import date, datetime
from urllib.parse import urlparse

import flask
from markupsafe import Markup, escape
from flask_principal import Permission, RoleNeed

from art17.dataset import CONVERTER_URLS
from art17.mixins import HabitatMixin, SpeciesMixin
from art17.models import (
    Config,
    Dataset,
    EtcDataHabitattypeAutomaticAssessment,
    EtcDataHabitattypeRegion,
    EtcDataSpeciesAutomaticAssessment,
    EtcDataSpeciesRegion,
    EtcDicSpeciesType,
    RegisteredUser,
    db,
    restricted_species_2013,
)
from instance.settings import EU_ASSESSMENT_MODE

from .utils import sanitize_html, str2num

DATE_FORMAT = "%Y-%m-%d %H:%M"
DEFAULT_MS = "EU27"

QUALITIES = {
    "B": "Bad",
    "P": "Poor",
    "G": "Good",
    "M": "Moderate",
    "U": "Unkown",
}

CONCLUSION_CLASSES = {
    "FV": "FV",
    "U1": "U1",
    "U1-": "U1M",
    "U1+": "U1P",
    "U2": "U2",
    "U2-": "U2M",
    "U2+": "U2P",
    "XX": "XX",
    "NA": "NA",
    "XU": "XU",
    "U2?": "U2U",
    "U1?": "U1U",
    "FV?": "FVU",
    "XX?": "XXU",
    "XU?": "XUU",
}

COUNTRY_ASSESSMENTS = {
    "FV": "Favourable (FV)",
    "U1": "Inadequate (U1)",
    "U1-": "Inadequate and deteriorating (U1-)",
    "U1+": "Inadequate but improving (U1+)",
    "U2": "Bad (U2)",
    "U2-": "Bad and deteriorating (U2-)",
    "U2+": "Bad but improving (U2+)",
    "XX": "Unknown (XX)",
    "NA": "Imposible to be assesed",
}

CONTRIB_METHOD = {
    "A": "favorable",
    "B": "improvement",
    "C": "deterioration",
    "D": "same",
    "E": "unknown",
}

CONTRIB_CONCLUSION = {
    "+": "improvement",
    "-": "deterioration",
    "0": "no change",
    "x": "not known",
}

NOT_REPORTED = ("N/A", "not reported")

TREND_OPTIONS = [
    ("x", "unknown"),
    ("0", "stable"),
    ("+", "increase"),
    ("-", "decrease"),
    NOT_REPORTED,
]

TREND_OPTIONS_OVERALL = [
    ("x", "unknown"),
    ("=", "stable"),
    ("+", "imporving"),
    ("-", "declining"),
    NOT_REPORTED,
]

NATURE_OF_CHANGE_OPTIONS = [
    ("a", "genuine change"),
    ("b1", "more accurate"),
    ("b2", "taxonomic review"),
    (
        "c1",
        "use of different methods to measure or evaluate individual "
        + "parameters in overall conservation status",
    ),
    ("c2", "use of different thresholds"),
    ("d", "no information about the nature of change"),
    (
        "e",
        "less accurate data than those used in the previous reporting "
        + "or absent data",
    ),
    ("nc", "no change"),
    NOT_REPORTED,
]

HABITAT_OPTIONS = [
    ("g", "good"),
    ("m", "moderate"),
    ("b", "bad"),
    ("u", "unknown"),
    NOT_REPORTED,
]

FAV_REF_OPTIONS = {
    "complementary_favourable_range": [
        (">", "more than current value"),
        (">>", "much more than current value"),
        ("x", "unknown"),
    ],
    "common": [
        (">", "more than current value"),
        (">>", "much more than current value"),
        ("<", "less than current value"),
        ("x", "unknown"),
    ],
    "2006": [("~", "approximately equal to current value")],
    "2012": [("≈", "approximately equal to current value")],
}

MANUAL_TOOLTIPS = {
    "method_range": "percentage_range_surface_area",
    "method_population": "percentage_population_mean_size",
    "method_future": "percentage_future",
    "method_habitat": "percentage_habitat_surface_area",
    "method_assessment": "percentage_assessment",
    "method_area": "percentage_coverage_surface_area",
    "method_structure": "percentage_structure",
}

HOMEPAGE_VIEW_NAME = "common.homepage"

common = flask.Blueprint("common", __name__)


def get_config():
    rows = Config.query.all()
    if len(rows) != 1:
        raise RuntimeError("There should be exactly one config row")
    return rows[0]


def before_consultation():
    cfg = get_config()
    if cfg.start_date:
        today = date.today()
        return cfg.start_date > today
    return False


def consultation_ended():
    cfg = get_config()
    if cfg.end_date:
        today = date.today()
        return cfg.end_date < today
    return False


def during_consultation_period():
    cfg = get_config()
    if cfg.start_date and cfg.end_date:
        today = date.today()
        return cfg.start_date <= today <= cfg.end_date
    return False


def get_default_period():
    from art17.auth import current_user

    conf = get_config()
    if not current_user.is_authenticated:
        if during_consultation_period():
            return conf.default_dataset_id
        else:
            return conf.default_public_dataset_id
    return conf.default_dataset_id


@common.app_template_global("public_view_on_latest_dataset")
def public_view_on_latest_dataset():
    from art17.auth import current_user

    conf = get_config()

    if not current_user.is_authenticated:
        if during_consultation_period():
            return True
        return conf.latest_dataset_public_view_enabled
    return True


@common.app_template_global("sta_cannot_change")
def sta_cannot_change():
    return sta_perm.can() and not during_consultation_period()


@common.app_template_global("assessor_cannot_change")
def assessor_cannot_change():
    # assessor should not be able to edit assessments during consultation
    return assessor_perm.can() and during_consultation_period()


admin_perm = Permission(RoleNeed("admin"))
sta_perm = Permission(RoleNeed("stakeholder"))
assessor_perm = Permission(RoleNeed("assessor"))
commission_perm = Permission(RoleNeed("commission"))


def is_public_user():
    """Call for authenticated users."""
    return not (
        admin_perm.can()
        or sta_perm.can()
        or assessor_perm.can()
        or commission_perm.can()
    )


@common.record
def register_permissions_in_template_globals(state):
    app = state.app

    app.jinja_env.globals["admin_perm"] = admin_perm
    app.jinja_env.globals["assessor_perm"] = assessor_perm
    app.jinja_env.globals["sta_perm"] = sta_perm
    app.jinja_env.globals["HOMEPAGE_VIEW_NAME"] = HOMEPAGE_VIEW_NAME
    app.jinja_env.globals["DEMO_SERVER"] = app.config.get("DEMO_SERVER", True)
    app.jinja_env.globals["SCRIPT_NAME"] = app.config.get("SCRIPT_NAME", "/article17")
    app.jinja_env.globals["EEA_PASSWORD_RESET"] = app.config.get(
        "EEA_PASSWORD_RESET", ""
    )


@common.app_context_processor
def inject_globals():
    from art17.auth import current_user

    cfg = get_config()

    today = date.today()
    if cfg.start_date:
        if cfg.end_date:
            consultation_started = cfg.start_date <= today <= cfg.end_date
        else:
            consultation_started = cfg.start_date <= today
    else:
        consultation_started = False
    is_public = not current_user.is_authenticated or is_public_user()

    return {
        "APP_BREADCRUMBS": [("Article 17", flask.url_for(HOMEPAGE_VIEW_NAME))],
        "consultation_started": consultation_started,
        "today": today,
        "start_date": cfg.start_date,
        "end_date": cfg.end_date,
        "is_public": is_public,
        "current_user": current_user,
    }


class MixinView(object):
    def __init__(self, mixin):
        self.mixin = mixin


def population_size_unit(row):

    min_size = row.population_minimum_size or ""
    max_size = row.population_maximum_size or ""
    filled = row.filled_population or "N/A"
    size_unit = row.population_size_unit or "N/A"

    if filled == "Min":
        min_size = "(%s)" % min_size
    if filled == "Max":
        max_size = "(%s)" % max_size

    if min_size or max_size:
        size_unit_value = "%s - %s" % (min_size, max_size)
    else:
        size_unit_value = "N/A"

    return "%s %s" % (str2num(size_unit_value), size_unit)


def population_size_unit_title(row, ds_schema):
    titles = []
    reason, agreed, other = "", "", ""
    if ds_schema == "2006":
        reason, agreed, other = "Reason for change: ", "Agreed: ", "Other: "
    elif ds_schema == "2012":
        reason, agreed, other = (
            "Reason for change if current value is different than in 2007: ",
            "Agreed units: ",
            "Alternative units: ",
        )
    titles.append(reason + (row.population_change_reason or "N/A"))
    titles.append(agreed + (row.population_units_agreed or "N/A"))
    titles.append(other + (row.population_units_other or "N/A"))
    if not titles:
        return ""
    return "\n".join(titles)


def population_ref(row):

    population_q = row.complementary_favourable_population_q or ""
    population = row.complementary_favourable_population
    filled = row.filled_complementary_favourable_population or ""

    if not (population_q or population):
        return "N/A"

    content = "%s(%s)" if filled else "%s%s"
    return content % (population_q, str2num(population, ""))


def favourable_ref_title(field):
    text_lines = ["Favourable reference value: "]
    if field in (
        "complementary_favourable_range",
        "complementary_favourable_area",
    ):
        text_lines.append(
            "(if only operator was used in MS data current value"
            " was inserted automatically)"
        )
    elif field == "complementary_favourable_population":
        text_lines.append(
            "(if only operator was used in MS data current value"
            "(min) was inserted automatically)"
        )
    return text_lines


def favourable_ref_title_habitat(field, schema):
    text_lines = favourable_ref_title(field)
    options = (
        FAV_REF_OPTIONS["common"][:-1]
        + FAV_REF_OPTIONS.get(schema, [])
        + FAV_REF_OPTIONS["common"][-1:]
    )
    text_lines.extend([" ".join(opt) for opt in options])
    return "\n".join(text_lines)


def favourable_ref_title_species(field, schema):
    text_lines = favourable_ref_title(field)
    options = (
        FAV_REF_OPTIONS.get(field, FAV_REF_OPTIONS["common"])[:-1]
        + FAV_REF_OPTIONS.get(schema, [])
        + FAV_REF_OPTIONS.get(field, FAV_REF_OPTIONS["common"])[-1:]
    )
    text_lines.extend([" ".join(opt) for opt in options])
    return "\n".join(text_lines)


def get_tooltip(row, method_field, model_auto_cls):
    tooltip_field = MANUAL_TOOLTIPS.get(method_field, "")
    if not tooltip_field:
        return ""
    query = (
        model_auto_cls.query.with_entities(getattr(model_auto_cls, tooltip_field))
        .filter_by(
            subject=row.subject,
            region=row.region,
            assessment_method=getattr(row, method_field),
            dataset_id=row.dataset_id,
        )
        .first()
    )
    return getattr(query, tooltip_field) if query else ""


def get_tooltip_for_species(row, method_field):
    return get_tooltip(row, method_field, EtcDataSpeciesAutomaticAssessment)


def get_tooltip_for_habitat(row, method_field):
    return get_tooltip(row, method_field, EtcDataHabitattypeAutomaticAssessment)


def get_original_record_url(row):
    if isinstance(row, EtcDataSpeciesRegion):
        page = "species"
        code = row.speciescode
    elif isinstance(row, EtcDataHabitattypeRegion):
        page = "habitat"
        code = row.habitatcode
    else:
        raise NotImplementedError
    if row.eu_country_code in ["EL", "GR"] and row.dataset.schema != "2018":
        schema = "2006"
    elif row.dataset:
        schema = row.dataset.schema
    else:
        schema = 0
    if schema == "2024":
        return ""
    if schema == "2018":
        return "{}#{}".format(row.filename, code)
    url_scheme = CONVERTER_URLS.get(schema, {})
    url_format = url_scheme.get(page, "")
    info = urlparse(row.envelope)
    url_form = url_format.format(
        scheme=info.scheme,
        host=info.netloc,
        path=info.path,
        filename=row.filename,
        region=row.region,
        subject=row.speciescode if page == "species" else row.habitatcode,
    )
    return url_form


LINE_BREAK = "<br/>"


def get_title_for_species_country_2024(row):
    s_info, s_type = "", ""
    s_name = row.speciesname or ""
    # now the species type is stored in presence_new field
    # so we need to use it to get the species type details
    # from EtcDicSpeciesType
    species_type = EtcDicSpeciesType.query.filter_by(
        dataset_id=row.dataset_id,
        abbrev=row.presence_new,
    ).first()
    if species_type:
        s_type = species_type.SpeciesType
    else:
        s_type = row.presence_new
    return s_name, s_info, s_type


def get_title_for_species_country(row):
    if row.dataset.schema == "2024":
        return get_title_for_species_country_2024(row)
    s_name, s_info, s_type = "", "", ""
    if (
        row.speciesname != row.assessment_speciesname
        or row.complementary_other_information
    ):
        s_name = row.speciesname or row.assessment_speciesname or ""
        s_info = row.complementary_other_information or ""
    if row.species_type_asses is False:
        s_type = (
            row.species_type_details.SpeciesType
            if row.species_type_details
            else row.species_type
        )
    if s_info:
        s_info = Markup("Information provided in the field 2.8.2: ") + Markup(
            str(escape(s_info)).replace("\n", LINE_BREAK)
        )
    return s_name, s_info, s_type


def get_title_for_habitat_country_2024(row):
    s_name, s_info, s_type = "", "", ""
    # now the habitat type is stored in presence_new field
    # so we need to use it to get the habitat type details
    # from EtcDicSpeciesType
    habitat_type = EtcDicSpeciesType.query.filter_by(
        dataset_id=row.dataset_id,
        abbrev=row.presence_new,
    ).first()
    if habitat_type:
        s_type = habitat_type.SpeciesType
    else:
        s_type = row.presence_new
    return s_name, s_info, s_type


def get_title_for_habitat_country(row):
    if row.dataset.schema == "2024":
        return get_title_for_habitat_country_2024(row)
    s_name, s_info, s_type = "", "", ""
    if row.complementary_other_information:
        s_info = row.complementary_other_information or ""
    if row.habitattype_type_asses == 0:
        s_type = (
            row.habitattype_type_details.SpeciesType
            if row.habitattype_type_details
            else row.habitattype_type
        )
    if s_info:
        s_info = Markup("Information provided in the field 2.7.5: ") + Markup(
            str(escape(s_info)).replace("\n", LINE_BREAK)
        )
    return s_name, s_info, s_type


EU_ASSESSMENT_USER_ID = "test_for_eu_assessment"


def acting_user():
    """Who adds assessments, comments and decisions: the logged-in user, or in
    EU_ASSESSMENT_MODE a shared test user (created when missing)."""
    from art17.auth import current_user

    if not EU_ASSESSMENT_MODE:
        return current_user
    user = db.session.get(RegisteredUser, EU_ASSESSMENT_USER_ID)
    if not user:
        user = RegisteredUser(
            id=EU_ASSESSMENT_USER_ID,
            fs_uniquifier=f"{EU_ASSESSMENT_USER_ID}_fs",
            name="Test_for_eu_assessment",
            account_date=datetime.now(),
        )
        db.session.add(user)
        db.session.commit()
    return user


def generate_map_url_2024(category, subject, region, map_href):
    if category not in ("species", "habitat"):
        return ""
    region_filter = f"filter;;region;{region};" if region else ""
    return (
        map_href
        + f"&url-filter={category};{subject};{region_filter}filterZoom&zoom_to_selection=true"
    )


def _map_href(dataset, category, sensitive):
    """The map URL of the dataset and the name of the subject code in it (2018)."""
    if category == "species":
        if sensitive:
            return dataset.sensitive_species_map_url, "speciescode"
        return dataset.species_map_url, "speciescode"
    if category == "habitat":
        return dataset.habitat_map_url, "habitatcode"
    raise RuntimeError("unknown category %r" % category)


def generate_map_url(dataset_id, category, subject, region, sensitive=False):
    dataset = db.session.get(Dataset, dataset_id)
    map_href, field_2018 = _map_href(dataset, category, sensitive)
    if not map_href:
        return ""
    if dataset.schema == "2024":
        return generate_map_url_2024(category, subject, region, map_href)
    if dataset.schema == "2018":
        region_param = "region=" + region if region else "region=%25"
        return "&".join([map_href, field_2018 + "=" + subject, region_param])
    if region:
        return map_href + "&CodeReg=" + subject + region
    return map_href + "&CCode=" + subject


@common.app_template_global("is_sensitive")
def get_sensitive_records(speciescode=""):
    return (
        db.session.query(restricted_species_2013)
        .filter_by(speciescode=speciescode)
        .all()
    )


@common.route("/", methods=["GET"])
def homepage():
    from art17.auth import current_user

    return flask.render_template(
        "homepage.html",
        **{
            "current_user": current_user,
        },
    )


@common.route("/_crashme", methods=["GET", "POST"])
def crashme():
    """Test page for the error reporting (Sentry), only with DEBUG on."""
    if not flask.current_app.debug:
        flask.abort(404)
    if flask.request.method == "POST":
        raise RuntimeError("Crashing as requested")
    return flask.render_template_string(
        '<form method="post"><input type="hidden" name="csrf_token" '
        'value="{{ csrf_token() }}"><button type="submit">crash</button></form>'
    )


@common.route("/_ping", methods=["GET"])
def ping():
    return "hello world: %d" % Config.query.count()


@common.route("/common/species/groups", endpoint="species-groups", methods=["GET"])
def species_groups():
    try:
        period = int(flask.request.args.get("period", ""))
    except ValueError:
        flask.abort(400)
    data = SpeciesMixin.get_groups(period)
    return flask.jsonify([list(row) for row in data])


@common.route("/common/habitat/groups", endpoint="habitat-groups", methods=["GET"])
def habitat_groups():
    from art17.progress import HabitatProgressTable

    try:
        period = int(flask.request.args.get("period", ""))
    except ValueError:
        flask.abort(400)
    if flask.request.args.get("table_view"):
        data = HabitatProgressTable.get_groups(period)
    else:
        data = HabitatMixin.get_groups(period)
    return flask.jsonify([list(row) for row in data])


@common.route("/config", methods=["GET", "POST"])
def config():
    from art17.forms import ConfigForm

    admin_perm.test()
    row = get_config()
    form = ConfigForm(flask.request.form, obj=row)

    if form.validate_on_submit():
        form.populate_obj(row)
        row.latest_dataset_public_view_enabled = (
            form.latest_dataset_public_view_enabled.data
        )
        db.session.commit()
        flask.flash("Configuration saved", "success")
        return flask.redirect(flask.url_for(".config"))

    return flask.render_template("config.html", form=form)


@common.route("/auth/details", methods=["GET", "POST"])
def change_details():
    from art17.auth import current_user

    if current_user.is_anonymous:
        flask.flash("You need to login to access this page.")
        return flask.redirect(flask.url_for(HOMEPAGE_VIEW_NAME))
    else:
        from art17.forms import ChangeDetailsForm

        form = ChangeDetailsForm(flask.request.form, obj=current_user)
        if form.validate_on_submit():
            flask.flash("Details updated successfully!", "success")
            form.populate_obj(current_user)
            role = form.data["role"]
            if role:
                datastore = flask.current_app.extensions["security"].datastore
                datastore.add_role_to_user(current_user, role)
                current_user_roles = [r.name for r in current_user.roles]
                expandable_roles = filter(lambda k: k not in [role], current_user_roles)
                for role in expandable_roles:
                    datastore.remove_role_from_user(current_user, role)
                datastore.commit()
            db.session.commit()

    return flask.render_template("change_details.html", form=form)


@common.app_template_filter("ugly_fix")
def ugly_fix(value):
    return value.replace("art17.eionet", "bd.eionet")


common.add_app_template_filter(sanitize_html, "sanitize_html")
