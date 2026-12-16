# coding: utf-8
import uuid

import ldap
import sqlalchemy
from flask import current_app as app
from flask_security import RoleMixin, UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Table,
    Text,
    func,
    or_,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import relationship

DEFAULT_MS = "EU27"
DATASET_ID_FK = "datasets.id"
USER_ID_FK = "registered_users.user"

db = SQLAlchemy()
Base = db.Model
metadata = db.Model.metadata
alembic_ignore_tables = ["species_name", "species_group", "habitat_group"]


def get_ldap_connection():
    ldap_url = "{}://{}:{}".format(
        app.config["EEA_LDAP_PROTOCOL"],
        app.config["EEA_LDAP_SERVER"],
        app.config["EEA_LDAP_PORT"],
    )
    conn = ldap.initialize(ldap_url)
    # Without timeouts a login hangs for minutes when LDAP is unreachable
    timeout = app.config.get("EEA_LDAP_TIMEOUT", 10)
    conn.set_option(ldap.OPT_NETWORK_TIMEOUT, timeout)
    conn.set_option(ldap.OPT_TIMEOUT, timeout)
    return conn


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(BigInteger(), primary_key=True, unique=True)
    latest = Column(Boolean, default=False)
    name = Column(String(255))
    schema = Column(String(7))
    species_map_url = Column(db.String(400), nullable=True)
    sensitive_species_map_url = Column(db.String(400), nullable=True)
    habitat_map_url = Column(db.String(400), nullable=True)
    is_readonly = Column(
        Boolean, default=True, nullable=False
    )  # mark as read-only after consultation has ended
    public_can_view_automatic_assessments = Column(
        Boolean, default=True, nullable=False
    )  # If true, unauthenticated users can view automatic assessments
    public_can_view_manual_assessments = Column(
        Boolean, default=True, nullable=False
    )  # If true, unauthenticated users can view manual assessments

    @property
    def stats(self):
        def get_count(q):
            count_q = q.statement.with_only_columns(func.count()).order_by(None)
            count = q.session.execute(count_q).scalar()
            return count

        return {
            "species_content": get_count(
                EtcDataSpeciesRegion.query.filter_by(dataset_id=self.id)
            ),
            "species_auto": get_count(
                EtcDataSpeciesAutomaticAssessment.query.filter_by(dataset_id=self.id)
            ),
            "species_manual": get_count(
                SpeciesManualAssessment.query.filter_by(dataset_id=self.id)
            ),
            "habitat_content": get_count(
                EtcDataHabitattypeRegion.query.filter_by(dataset_id=self.id)
            ),
            "habitat_auto": get_count(
                EtcDataHabitattypeAutomaticAssessment.query.filter_by(
                    dataset_id=self.id
                )
            ),
            "habitat_manual": get_count(
                HabitattypesManualAssessment.query.filter_by(dataset_id=self.id)
            ),
        }

    def __str__(self):
        return self.name or self.id


t_comments_read = Table(
    "comments_read",
    metadata,
    Column("id_comment", ForeignKey("comments.id"), nullable=False),
    Column(
        "reader_user_id",
        String(50),
        ForeignKey(USER_ID_FK),
        nullable=False,
    ),
)


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, unique=True, autoincrement=True)
    region = Column(String(4), nullable=False)
    assessment_speciesname = Column(String(50), nullable=False)
    user_id = Column("user", String(50), nullable=False)
    MS = Column("ms", String(4), nullable=False, default=DEFAULT_MS)
    comment = Column(Text)
    author_id = Column("author", String(50), nullable=False)
    post_date = Column(String(16), nullable=False)
    deleted = Column(Boolean)
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        nullable=False,
    )

    record = relationship(
        "SpeciesManualAssessment",
        primaryjoin=(
            "and_(SpeciesManualAssessment.assessment_speciesname=="
            "Comment.assessment_speciesname,"
            "SpeciesManualAssessment.region==Comment.region,"
            "SpeciesManualAssessment.user_id==Comment.user_id,"
            "SpeciesManualAssessment.dataset_id==Comment.dataset_id,"
            "SpeciesManualAssessment.MS==Comment.MS)"
        ),
        foreign_keys=[assessment_speciesname, region, user_id, MS],
        backref="comments",
    )
    author = relationship(
        "RegisteredUser",
        primaryjoin="Comment.author_id==RegisteredUser.id",
        foreign_keys=author_id,
    )
    user = relationship(
        "RegisteredUser",
        primaryjoin="Comment.user_id==RegisteredUser.id",
        overlaps="comments,record",
        foreign_keys=user_id,
    )
    readers = relationship(
        "RegisteredUser",
        secondary=t_comments_read,
        backref="read_species_comments",
        overlaps="comments, record",
    )

    def read_for(self, user):
        return user in self.readers

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname

    @subject.setter
    def subject(self, value):
        self.assessment_speciesname = value


class DicCountryCode(Base):
    __tablename__ = "dic_country_codes"

    code = Column(String(3), primary_key=True)
    codeEU = Column("codeeu", String(3), default="")
    name = Column(String(40))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDataHabitattypeAutomaticAssessment(Base):
    __tablename__ = "etc_data_habitattype_automatic_assessment"

    country = Column(String(4))
    assessment_method = Column(String(10), primary_key=True, nullable=False)
    order = Column(Integer)
    habitatcode = Column(String(4), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    range_surface_area = Column(String(100))
    percentage_range_surface_area = Column(String(100))
    range_trend = Column(String(100))
    percentage_range_trend = Column(String(100))
    range_yearly_magnitude = Column(String(100))
    complementary_favourable_range = Column(String(100))
    derived_perc_range_FRR = Column(String(100))
    derived_favourable_reference_range_min = Column(String(100))
    derived_favourable_reference_range_max = Column(String(100))
    derived_favourable_reference_range_mean = Column(String(100))
    coverage_surface_area_min = Column(String(100))
    coverage_surface_area_max = Column(String(100))
    coverage_surface_area = Column(String(100))
    coverage_estimate_type = Column(String(50))
    coverage_method = Column(String(50))
    percentage_coverage_surface_area = Column(String(100))
    coverage_trend = Column(String(100))
    percentage_coverage_trend = Column(String(100))
    coverage_yearly_magnitude = Column(String(100))
    complementary_favourable_area = Column(String(100))
    derived_perc_area_FRA = Column(String(100))
    derived_favourable_reference_area_min = Column(String(100))
    derived_favourable_reference_area_max = Column(String(100))
    derived_favourable_reference_area_mean = Column(String(100))
    coverage_trend_magnitude_etc = Column(String(100))
    hab_condition_good = Column(String(100))
    hab_condition_notgood = Column(String(100))
    hab_condition_unknown = Column(String(100))
    hab_condition_trend = Column(String(10))
    percentage_hab_condition_trend = Column(String(100))
    conclusion_range = Column(String(3))
    conclusion_range_gis = Column(String(3))
    conclusion_area = Column("conclusion_coverage", String(3))
    conclusion_area_gis = Column("conclusion_coverage_gis", String(3))
    percentage_structure = Column(String(100))
    conclusion_structure = Column(String(3))
    future_range = Column(String(100))
    future_area = Column(String(100))
    future_structure = Column(String(100))
    percentage_future = Column(String(100))
    conclusion_future = Column(String(3))
    percentage_assessment = Column(String(100))
    conclusion_assessment = Column(String(3))
    percentage_assessment_trend = Column(String(100))
    conclusion_assessment_trend = Column(String(3))
    percentage_assessment_trend_unfavourable = Column(String(100))
    conclusion_assessment_change = Column(String(2))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    range_grid_area = Column(String(100))
    percentage_range_grid_area = Column(String(100))
    distribution_grid_area = Column(String(100))
    percentage_distribution_grid_area = Column(String(100))
    percentage_assessment_change = Column(String(100))
    percentage_assessment_trend_change = Column(String(100))
    assessment_needed = Column(BigInteger())
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        default=4,
        primary_key=True,
    )
    use_for_statistics = Column(Boolean)

    @hybrid_property
    def subject(self):
        return self.habitatcode


class EtcDataHabitattypeRegion(Base):
    __tablename__ = "etc_data_habitattype_regions"

    country = Column(String(3), primary_key=True, nullable=False)
    eu_country_code = Column(String(3))
    delivery = Column(Boolean)
    envelope = Column(String(50))
    envelope_text = Column(Text)
    filename = Column(String(300))
    region = Column(String(4), primary_key=True, nullable=False)
    region_ms = Column(String(4))  # region_orig for period 2018
    region_changed = Column(Boolean)
    group = Column(String(21))
    annex = Column(String(11))
    annex_I = Column("annex_i", String(5))
    priority = Column(String(1))
    code = Column(String(4))
    habitatcode = Column(String(4), primary_key=True)
    presence_new = Column(String(60))  # presence
    habitattype_type = Column(String(10))
    habitattype_type_asses = Column(Boolean)
    range_surface_area = Column(Float(asdecimal=True))
    range_change_reason = Column(String(150))
    percentage_range_surface_area = Column(Float(asdecimal=True))
    range_trend = Column(String(10))
    range_trend_method = Column(String(50))
    range_yearly_magnitude = Column(Float(asdecimal=True))
    complementary_favourable_range_q = Column(String(2))
    complementary_favourable_range = Column(Float(asdecimal=True))
    coverage_surface_area_min = Column(Float(asdecimal=True))
    coverage_surface_area_max = Column(Float(asdecimal=True))
    coverage_surface_area = Column(Float(asdecimal=True))
    coverage_etc = Column(Float(asdecimal=True))
    coverage_estimate_type = Column(String(50))
    coverage_method = Column(String(50))
    coverage_change_reason = Column(String(150))
    percentage_coverage_surface_area = Column(Float(asdecimal=True))
    coverage_trend = Column(String(3))
    coverage_trend_method = Column(String(50))
    coverage_yearly_magnitude = Column(Float(asdecimal=True))
    H_5_8_a_short_term_trend_magnitude_min = Column(String(50))
    H_5_8_b_short_term_trend_magnitude_max = Column(String(50))
    H_5_8_c_short_term_trend_magnitude_predefined = Column(String(50))
    H_5_8_d_short_term_trend_magnitude_unknown = Column(String(50))
    derived_area_trend_magnitude = Column(String(50))
    derived_favourable_reference_range_combined = Column(String(23))
    derived_favourable_reference_range_min = Column(String(100))
    derived_favourable_reference_range_max = Column(String(100))
    derived_favourable_reference_range_mean = Column(String(100))
    H_4_12_b_favourable_reference_range_predefined = Column(String(23))
    complementary_favourable_area_q = Column(String(2))
    complementary_favourable_area = Column(Float(asdecimal=True))
    derived_favourable_reference_area_combined = Column(String(23))
    derived_favourable_reference_area_min = Column(String(100))
    derived_favourable_reference_area_max = Column(String(100))
    derived_favourable_reference_area_mean = Column(String(100))
    H_5_15_b_favourable_reference_area_predefined = Column(String(23))
    hab_condition_good_min = Column(Float(asdecimal=True))
    hab_condition_good_max = Column(Float(asdecimal=True))
    hab_condition_notgood_min = Column(Float(asdecimal=True))
    hab_condition_notgood_max = Column(Float(asdecimal=True))
    hab_condition_unknown_min = Column(Float(asdecimal=True))
    hab_condition_unknown_max = Column(Float(asdecimal=True))
    derived_condition_good_mean = Column(Float(asdecimal=True))
    derived_condition_notgood_mean = Column(Float(asdecimal=True))
    derived_condition_unknown_mean = Column(Float(asdecimal=True))
    hab_condition_method = Column(String(50))
    hab_condition_good = Column(Float(asdecimal=True))
    hab_condition_notgood = Column(Float(asdecimal=True))
    hab_condition_unknown = Column(Float(asdecimal=True))
    percentage_hab_condition_good = Column(Float(asdecimal=True))
    hab_condition_trend = Column(String(50))
    hab_condition_trend_method = Column(String(50))
    future_range = Column(String(20))
    future_area = Column(String(20))
    future_structure = Column(String(20))
    conclusion_range = Column(String(3))
    conclusion_area = Column(String(3))
    conclusion_structure = Column(String(3))
    conclusion_future = Column(String(3))
    conclusion_assessment = Column(String(3))
    conclusion_assessment_trend = Column(String(3))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    conclusion_assessment_change = Column(String(20))
    conclusion_assessment_trend_change = Column(String(20))
    range_quality = Column(String(13))
    coverage_quality = Column(String(13))
    complementary_other_information = Column(Text)
    complementary_other_information_english = Column(Text)
    range_grid_area = Column(Float(asdecimal=True))
    percentage_range_grid_area = Column(Float(asdecimal=True))
    distribution_grid_area = Column(Float(asdecimal=True))
    distribution_method = Column(String(50))
    percentage_distribution_grid_area = Column(Float(asdecimal=True))
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        default=4,
        primary_key=True,
    )
    dataset = relationship(Dataset)

    remote_url_2006 = Column(String(350), nullable=True)
    remote_url_2012 = Column(String(350), nullable=True)

    use_for_statistics = Column(Boolean)

    habitat = relationship(
        "EtcDicHdHabitat",
        primaryjoin="EtcDicHdHabitat.habcode==EtcDataHabitattypeRegion.subject",
        foreign_keys=[habitatcode],
    )

    habitattype_type_details = relationship(
        "EtcDicSpeciesType",
        primaryjoin="EtcDataHabitattypeRegion.habitattype_type==EtcDicSpeciesType.abbrev",
        foreign_keys=habitattype_type,
    )

    lu_factsheets = relationship(
        "LuHdHabitatFactsheet",
        primaryjoin="LuHdHabitatFactsheet.habcode==EtcDataHabitattypeRegion.subject",
        overlaps="habitat",
        foreign_keys=[habitatcode],
    )

    @property
    def is_assesm(self):
        return self.habitattype_type_asses is False

    @hybrid_property
    def subject(self):
        return self.habitatcode

    @hybrid_property
    def presence(self):
        return self.habitattype_type_asses


class EtcDataHcoveragePressure(Base):
    __tablename__ = "etc_data_hcoverage_pressures"

    eu_country_code = Column(String(2), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    habitatcode = Column(String(4), primary_key=True, nullable=False, default="0")
    pressure = Column(String(3), primary_key=True, nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDataHcoverageThreat(Base):
    __tablename__ = "etc_data_hcoverage_threats"

    eu_country_code = Column(String(2), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    habitatcode = Column(String(4), primary_key=True, nullable=False, default="0")
    threat = Column(String(3), primary_key=True, nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDataSpeciesAutomaticAssessment(Base):
    __tablename__ = "etc_data_species_automatic_assessment"

    country = Column(String(10))
    assessment_method = Column(String(10), primary_key=True, nullable=False)
    order = Column(Integer)
    assessment_speciescode = Column(BigInteger())
    assessment_speciesname = Column(String(60), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    range_surface_area = Column(String(100))
    percentage_range_surface_area = Column(String(100))
    range_trend = Column(String(100))
    percentage_range_trend = Column(String(100))
    range_yearly_magnitude = Column(String(100))
    complementary_favourable_range = Column(String(100))
    derived_perc_range_FRR = Column(String(100))
    derived_favourable_reference_range_min = Column(String(100))
    derived_favourable_reference_range_max = Column(String(100))
    derived_favourable_reference_range_mean = Column(String(100))
    population_minimum_size = Column(String(100))
    population_maximum_size = Column(String(100))
    population_size = Column(String(100))
    population_size_unit = Column(String(20))
    population_size_class = Column(String(50))
    population_estimate_type = Column(String(50))
    population_method = Column(String(50))
    percentage_population_mean_size = Column(String(100))
    population_trend = Column(String(100))
    percentage_population_trend = Column(String(100))
    population_yearly_magnitude = Column(String(100))
    complementary_favourable_population = Column(String(100))
    derived_perc_population_FRP = Column(String(100))
    complementary_favourable_population_predefined = Column(String(100))
    derived_favourable_reference_population_min = Column(String(100))
    derived_favourable_reference_population_max = Column(String(100))
    derived_favourable_reference_population_mean = Column(String(100))
    complementary_favourable_population_unit = Column(String(20))
    population_trend_magnitude_etc = Column(String(100))
    habitat_surface_area = Column(String(100))
    percentage_habitat_surface_area = Column(String(100))
    habitat_trend = Column(String(100))
    complementary_suitable_habitat = Column(String(100))
    habitat_sufficiency_occupied = Column(String(20))
    habitat_sufficiency_unoccupied = Column(String(20))
    percentage_habitat_sufficiency = Column(String(100))
    percentage_future = Column(String(100))
    conclusion_range = Column(String(3))
    conclusion_range_gis = Column(String(3))
    conclusion_population = Column(String(3))
    conclusion_population_gis = Column(String(3))
    conclusion_habitat = Column(String(3))
    conclusion_habitat_gis = Column(String(3))
    future_range = Column(String(200))
    future_population = Column(String(200))
    future_habitat = Column(String(200))
    conclusion_future = Column(String(3))
    percentage_assessment = Column(String(100))
    conclusion_assessment = Column(String(3))
    percentage_assessment_trend = Column(String(100))
    percentage_assessment_trend_unfavourable = Column(String(100))
    conclusion_assessment_trend = Column(String(3))
    conclusion_assessment_change = Column(String(20))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    range_grid_area = Column(String(100))
    percentage_range_grid_area = Column(String(100))
    distribution_grid_area = Column(String(100))
    percentage_distribution_grid_area = Column(String(100))
    assessment_needed = Column(Integer)
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        default=4,
        primary_key=True,
    )
    percentage_assessment_change = Column(String(100))
    percentage_assessment_trend_change = Column(String(200))
    use_for_statistics = Column(Boolean)

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname


class EtcDataSpeciesRegion(Base):
    __tablename__ = "etc_data_species_regions"

    country = Column(String(3), primary_key=True, nullable=False)
    eu_country_code = Column(String(3))
    delivery = Column(Boolean)
    envelope = Column(String(50))
    envelope_text = Column(Text)
    filename = Column(String(300))
    region = Column(String(4), primary_key=True, nullable=False)
    region_ms = Column(String(4))  # region_orig for period 2018
    region_was_changed = Column(Boolean)
    group_old = Column("group", String(21))
    group = Column("tax_group", String(20))
    tax_order = Column(Integer)
    upper_group = Column(String(30))
    mid_group = Column(String(20))
    family = Column(String(30))
    annex = Column(String(11))
    annex_II = Column("annex_ii", String(5))
    annex_II_exception = Column("annex_ii_exception", Integer)
    priority = Column(String(10))
    annex_IV = Column("annex_iv", String(5))
    annex_IV_exception = Column("annex_iv_exception", Integer)
    annex_V = Column("annex_v", String(5))
    annex_V_addition = Column("annex_v_addition", Integer)
    code = Column(String(50))
    speciescode = Column(String(32), primary_key=True)
    speciesname = Column(String(50))
    species_name_different = Column(Boolean)
    eunis_species_code = Column(Integer)
    valid_speciesname = Column(String(50))
    n2000_species_code = Column(Integer)
    speciescode_IRM = Column("speciescode_irm", String(10))  # 2018 n2000_species_code
    assessment_speciescode = Column(Integer)
    assessment_speciesname = Column(String(60))  # assessment_speciesname
    assessment_speciesname_changed = Column(Integer)
    presence_new = Column(String(60))  # presence
    grouped_assessment = Column(Boolean)
    species_type = Column(String(10))
    species_type_asses = Column(Boolean)
    range_surface_area = Column(Float(asdecimal=True))
    range_change_reason = Column(String(150))
    range_trend = Column(String(10))
    range_trend_method = Column(String(50))
    range_yearly_magnitude = Column(Float(asdecimal=True))
    complementary_favourable_range_q = Column(String(2))
    complementary_favourable_range = Column(Float(asdecimal=True))
    derived_favourable_reference_range_combined = Column(String(23))
    derived_favourable_reference_range_min = Column(String(100))
    derived_favourable_reference_range_max = Column(String(100))
    derived_favourable_reference_range_mean = Column(String(100))
    S_5_12_b_favourable_reference_range_predefined = Column(String(23))
    population_minimum_size = Column(Float(asdecimal=True))
    population_maximum_size = Column(Float(asdecimal=True))
    population_size_unit = Column(String(10))
    S_6_2_e_population_size_class = Column(String(23))
    S_6_4_population_size_quality_of_extrapolation = Column(String(23))
    population_size = Column(Float(asdecimal=True))  # best value
    percentage_range_surface_area = Column(Float(asdecimal=True))
    population_estimate_type = Column(String(50))
    population_method = Column(String(50))
    population_alt_size = Column(Float(asdecimal=True))
    population_alt_size_min = Column(Float(asdecimal=True))
    population_alt_size_max = Column(Float(asdecimal=True))
    population_alt_size_unit = Column(String(50))
    population_alt_estimate_type = Column(String(50))
    percentage_population_minimum_size = Column(Float(asdecimal=True))
    percentage_population_maximum_size = Column(Float(asdecimal=True))
    filled_population = Column(String(3))
    population_units_agreed = Column(String(50))
    population_units_change = Column(Boolean)
    population_units_other = Column(String(50))
    population_change_reason = Column(String(150))
    number_of_different_population_units = Column(Integer)
    different_population_percentage = Column(Boolean)
    percentage_population_mean_size = Column(Float(asdecimal=True))
    popsize_etc = Column(Float(asdecimal=True))
    population_trend = Column(String(10))
    population_trend_method = Column(String(50))
    S_6_11_a_short_term_trend_magnitude_min = Column(Float(asdecimal=True))
    S_6_11_b_short_term_trend_magnitude_max = Column(Float(asdecimal=True))
    S_6_11_c_short_term_trend_magnitude_predefined = Column(String(50))
    S_6_11_d_short_term_trend_magnitude_unknown = Column(Boolean)
    derived_population_size_trend_magnitude = Column(String(23))
    population_yearly_magnitude = Column(Float(asdecimal=True))
    complementary_favourable_population_q = Column(String(4))
    complementary_favourable_population = Column(Float(asdecimal=True))
    complementary_favourable_population_unit = Column(String(50))
    S_6_18_c_favourable_reference_population_unknown = Column(Boolean)
    derived_favourable_reference_population_combined = Column(String(23))
    derived_favourable_reference_population_min = Column(String(100))
    derived_favourable_reference_population_max = Column(String(100))
    derived_favourable_reference_population_mean = Column(String(100))
    S_6_18_b_favourable_reference_population_predefined = Column(String(23))
    filled_complementary_favourable_population = Column(String(3))
    habitat_surface_area = Column(Float(asdecimal=True))
    habitat_change_reason = Column(String(150))
    habitat_sufficiency_occupied = Column(String(20))
    habitat_sufficiency_method = Column(String(20))
    S_7_1_b_habitat_sufficiency_occupied_quality = Column(String(25))
    S_7_2_habitat_sufficiency_method_quality = Column(String(25))
    habitat_sufficiency_unoccupied = Column(String(20))
    percentage_habitat_surface_area = Column(Float(asdecimal=True))
    habitat_trend = Column(String(10))
    habitat_trend_method = Column(String(50))
    complementary_suitable_habitat = Column(Float(asdecimal=True))
    future_range = Column(String(20))
    future_population = Column(String(20))
    future_habitat = Column(String(20))
    future_prospects = Column(String(4))
    conclusion_range = Column(String(3))
    conclusion_population = Column(String(3))
    conclusion_habitat = Column(String(3))
    conclusion_future = Column(String(3))
    conclusion_assessment = Column(String(3))
    conclusion_assessment_trend = Column(String(4))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    conclusion_assessment_change = Column(String(20))
    conclusion_assessment_trend_change = Column(String(20))
    range_quality = Column(String(13))
    population_quality = Column(String(13))
    habitat_quality = Column(String(13))
    complementary_other_information = Column(Text)
    complementary_other_information_english = Column(Text)
    range_grid_area = Column(Float(asdecimal=True))
    percentage_range_grid_area = Column(Float(asdecimal=True))
    distribution_grid_area = Column(Float(asdecimal=True))
    distribution_method = Column(String(50))
    percentage_distribution_grid_area = Column(Float(asdecimal=True))
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        default=4,
        primary_key=True,
    )
    dataset = relationship(Dataset)
    use_for_statistics = Column(Boolean)
    population_unit = Column(String(20))  # this is actually population_size_unit

    remote_url_2006 = Column(String(350), nullable=True)
    remote_url_2012 = Column(String(350), nullable=True)
    species_type_details = relationship(
        "EtcDicSpeciesType",
        primaryjoin=(
            "and_(EtcDataSpeciesRegion.species_type==EtcDicSpeciesType.abbrev,"
            "EtcDataSpeciesRegion.dataset_id==EtcDicSpeciesType.dataset_id)"
        ),
        foreign_keys=species_type,
    )

    @property
    def is_assesm(self):
        return self.species_type_asses is False

    @property
    def mapcode(self):
        if self.dataset.schema in ["2018", "2024"]:
            return self.speciescode
        if self.speciescode in ("1033", "1763", "2016", "2527"):
            return self.speciescode
        return str(self.n2000_species_code)

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname

    @hybrid_property
    def presence(self):
        return self.species_type_asses


class EtcDataSpopulationPressure(Base):
    __tablename__ = "etc_data_spopulation_pressures"

    eu_country_code = Column(String(2), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    n2000_species_code = Column(
        BigInteger(), primary_key=True, nullable=False, default=0
    )
    assessment_speciesname = Column(String(60), nullable=False)
    pressure = Column(String(3), primary_key=True, nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDataSpopulationThreat(Base):
    __tablename__ = "etc_data_spopulation_threats"

    eu_country_code = Column(String(2), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    n2000_species_code = Column(
        BigInteger(), primary_key=True, nullable=False, default=0
    )
    assessment_speciesname = Column(String(60), nullable=False)
    threat = Column(String(3), primary_key=True, nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDicBiogeoreg(Base):
    __tablename__ = "etc_dic_biogeoreg"

    reg_code = Column(String(4), primary_key=True)
    reg_name = Column(String(60))
    ordine = Column(BigInteger())
    order = Column(BigInteger())

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @classmethod
    def get_region_name(cls, reg_code, dataset_id):
        return (
            cls.query.with_entities(cls.reg_name)
            .filter(cls.reg_code == reg_code, cls.dataset_id == dataset_id)
            .first()
        )


class EtcDicConclusion(Base):
    __tablename__ = "etc_dic_conclusion"

    order = Column(SmallInteger())
    conclusion = Column(String(3), primary_key=True)
    details = Column(String(90))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @classmethod
    def all(cls, dataset_id):
        return (
            cls.query.with_entities(cls.conclusion)
            .filter_by(dataset_id=dataset_id)
            .order_by(cls.conclusion)
        )


class EtcDicDecision(Base):
    __tablename__ = "etc_dic_decision"

    order = Column(SmallInteger())
    decision = Column(String(4), primary_key=True)
    details = Column(String(70))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDicHdHabitat(Base):
    __tablename__ = "etc_dic_hd_habitats"

    habcode = Column(String(4), primary_key=True)
    group = Column(String(40))
    priority = Column(BigInteger(), nullable=False)
    name = Column(String(255), nullable=False)
    shortname = Column(String(70))
    annex_I_comments = Column("annex_i_comments", String(30))
    marine = Column(BigInteger())

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDicMethod(Base):
    __tablename__ = "etc_dic_method"

    order = Column(SmallInteger())
    method = Column(String(10), primary_key=True)
    details = Column(String(125))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @classmethod
    def all(cls, dataset_id):
        return (
            cls.query.filter(cls.method != "")
            .filter_by(dataset_id=dataset_id)
            .with_entities(cls.method)
            .order_by(cls.method)
        )


class EtcDicPopulationUnit(Base):
    __tablename__ = "etc_dic_population_units"

    order = Column(SmallInteger())
    population_units = Column(String(32), primary_key=True)
    details = Column(String(40))
    code = Column(String(32))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @classmethod
    def all(cls, dataset_id):
        return (
            cls.query.with_entities(cls.population_units, cls.details)
            .filter_by(dataset_id=dataset_id)
            .order_by(cls.order)
        )


class EtcDicSpeciesType(Base):
    __tablename__ = "etc_dic_species_type"

    SpeciesTypeID = Column("speciestypeid", Integer, primary_key=True)
    SpeciesType = Column("speciestype", String(127))
    Assessment = Column("assessment", String(127))
    Note = Column("note", String(255))
    abbrev = Column(String(5))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class EtcDicTrend(Base):
    __tablename__ = "etc_dic_trend"

    id = Column(SmallInteger(), primary_key=True)
    trend = Column(String(3))
    details = Column(String(125))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @classmethod
    def all(cls, dataset_id):
        return cls.query.with_entities(cls.trend).filter_by(dataset_id=dataset_id).all()


class EtcQaErrorsHabitattypeManualChecked(Base):
    __tablename__ = "etc_qa_errors_habitattype_manual_checked"

    country = Column(String(3), primary_key=True, nullable=False)
    eu_country_code = Column(String(2))
    filename = Column(String(60), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    habitatcode = Column(String(50))
    suspect_value = Column(String(150), nullable=False, default="")
    error_code = Column(BigInteger(), primary_key=True, nullable=False)
    error_description = Column(Text)
    field = Column("flagfield", String(40))
    text = Column("flagtext", String(65))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @hybrid_property
    def subject(self):
        return self.habitatcode


class EtcQaErrorsSpeciesManualChecked(Base):
    __tablename__ = "etc_qa_errors_species_manual_checked"

    country = Column(String(3), primary_key=True, nullable=False)
    eu_country_code = Column(String(2))
    filename = Column(String(60), primary_key=True, nullable=False)
    region = Column(String(4), primary_key=True, nullable=False)
    assessment_speciesname = Column(String(60))
    suspect_value = Column(String(150), nullable=False, default="")
    error_code = Column(BigInteger(), primary_key=True, nullable=False)
    error_description = Column(Text)
    field = Column("flagfield", String(40))
    text = Column("flagtext", String(65))

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname


t_habitat_comments_read = Table(
    "habitat_comments_read",
    metadata,
    Column("id_comment", ForeignKey("habitat_comments.id"), nullable=False),
    Column(
        "reader_user_id",
        String(50),
        ForeignKey(USER_ID_FK),
        nullable=False,
    ),
)


class HabitatComment(Base):
    __tablename__ = "habitat_comments"

    id = Column(Integer, primary_key=True, unique=True)
    region = Column(String(4), nullable=False)
    habitat = Column(String(50), nullable=False)
    user_id = Column("user", String(50), nullable=False)
    MS = Column("ms", String(4), nullable=False, default=DEFAULT_MS)
    comment = Column(Text)
    author_id = Column("author", String(50), nullable=False)
    post_date = Column(String(16), nullable=False)
    deleted = Column(Boolean)
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        nullable=False,
    )

    record = relationship(
        "HabitattypesManualAssessment",
        primaryjoin=(
            "and_(HabitattypesManualAssessment.habitatcode=="
            "HabitatComment.habitat,"
            "HabitattypesManualAssessment.region==HabitatComment.region,"
            "HabitattypesManualAssessment.user_id==HabitatComment.user_id,"
            "HabitattypesManualAssessment.dataset_id==HabitatComment.dataset_id,"
            "HabitattypesManualAssessment.MS==HabitatComment.MS)"
        ),
        foreign_keys=[habitat, region, user_id, MS],
        backref="comments",
    )
    author = relationship(
        "RegisteredUser",
        primaryjoin="HabitatComment.author_id==RegisteredUser.id",
        foreign_keys=author_id,
    )
    user = relationship(
        "RegisteredUser",
        primaryjoin="HabitatComment.user_id==RegisteredUser.id",
        overlaps="comments,record",
        foreign_keys=user_id,
    )
    readers = relationship(
        "RegisteredUser",
        secondary=t_habitat_comments_read,
        backref="read_habitat_comments",
    )

    def read_for(self, user):
        return user in self.readers

    @hybrid_property
    def subject(self):
        return self.habitat

    @subject.setter
    def subject(self, value):
        self.habitat = value


t_habitat_group = Table(
    "habitat_group",
    metadata,
    Column("habitatcode", String(4)),
    Column("group", String(21)),
)


class HabitattypesManualAssessment(Base):
    __tablename__ = "habitattypes_manual_assessment"

    MS = Column("ms", String(4), primary_key=True, nullable=False, default=DEFAULT_MS)
    region = Column(String(4), primary_key=True, nullable=False)
    habitatcode = Column(String(50), primary_key=True, nullable=False)
    range_surface_area = Column(String(50))
    range_trend = Column(String(3))
    range_yearly_magnitude = Column(String(50))
    complementary_favourable_range = Column(String(50))
    complementary_favourable_range_q = Column(String(2))
    derived_perc_range_FRR = Column(String(100))
    coverage_surface_area = Column(String(50))
    coverage_surface_area_min = Column(String(50))
    coverage_surface_area_max = Column(String(50))
    coverage_trend = Column(String(3))
    coverage_yearly_magnitude = Column(String(50))
    complementary_favourable_area = Column(String(50))
    complementary_favourable_area_q = Column(String(2))
    derived_perc_area_FRA = Column(String(100))
    method_range = Column(String(3))
    conclusion_range = Column(String(2))
    method_area = Column(String(3))
    conclusion_area = Column(String(2))
    hab_condition_good = Column(String(50))
    hab_condition_good_min = Column(String(50))
    hab_condition_good_max = Column(String(50))
    hab_condition_good_best = Column(String(50))
    hab_condition_notgood = Column(String(50))
    hab_condition_notgood_min = Column(String(50))
    hab_condition_notgood_max = Column(String(50))
    hab_condition_notgood_best = Column(String(50))
    hab_condition_unknown = Column(String(50))
    hab_condition_unknown_min = Column(String(50))
    hab_condition_unknown_max = Column(String(50))
    hab_condition_unknown_best = Column(String(50))
    hab_condition_trend = Column(String(5))
    method_structure = Column(String(3))
    conclusion_structure = Column(String(2))
    method_future = Column(String(3))
    future_range = Column(String(20))
    future_area = Column(String(20))
    future_structure = Column(String(20))
    conclusion_future = Column(String(2))
    method_assessment = Column(String(3))
    conclusion_assessment = Column(String(2))
    conclusion_assessment_trend = Column(String(10))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    conclusion_assessment_change = Column(String(20))
    conclusion_assessment_trend_change = Column(String(20))
    method_target1 = Column(String(3))
    conclusion_target1 = Column(String(3))
    backcasted_2007 = Column(String(4))
    user_id = Column("user", String(50), primary_key=True, nullable=False, default="")
    last_update = Column(String(16))
    deleted = Column("deleted_record", Boolean)
    decision = Column(String(3))
    user_decision_id = Column("user_decision", String(50))
    last_update_decision = Column(String(16))
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    user = relationship(
        "RegisteredUser",
        primaryjoin="HabitattypesManualAssessment.user_id==RegisteredUser.id",
        foreign_keys=user_id,
    )
    user_decision = relationship(
        "RegisteredUser",
        primaryjoin="HabitattypesManualAssessment.user_decision_id==RegisteredUser.id",
        foreign_keys=user_decision_id,
    )
    dataset = relationship(Dataset)

    def comments_count_read(self, user):
        if not self.comments or not user:
            return 0

        return (
            db.session.query(HabitatComment.id)
            .join(t_habitat_comments_read)
            .filter(HabitatComment.habitat == self.habitatcode)
            .filter(HabitatComment.region == self.region)
            .filter(HabitatComment.MS == self.MS)
            .filter(HabitatComment.user_id == self.user_id)
            .filter(HabitatComment.dataset_id == self.dataset_id)
            .filter(t_habitat_comments_read.c.reader_user_id == user)
            .filter(
                or_(
                    HabitatComment.deleted.is_(False),
                    HabitatComment.deleted.is_(None),
                )
            )
            .count()
        )

    @hybrid_property
    def subject(self):
        return self.habitatcode

    @subject.setter
    def subject(self, value):
        self.habitatcode = value

    def undeleted_comments(self, user_id):
        if not user_id:
            user = None
        else:
            user = RegisteredUser.query.filter_by(id=user_id).first()
        return [
            c
            for c in self.comments
            if not c.deleted
            or c.author_id == user_id
            or (user and user.has_role("admin"))
        ]


class LuHdHabitat(Base):
    __tablename__ = "lu_hd_habitats"

    habcode = Column(String(4), primary_key=True)
    group = Column(String(40))
    priority = Column(BigInteger(), nullable=False)
    name = Column(String(155), nullable=False)
    annex_I_comments = Column("annex_i_comments", String(30))
    marine = Column(BigInteger())

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class LuHdHabitatFactsheet(Base):
    __tablename__ = "lu_hd_habitats_factsheets"

    habcode = Column(String(4), primary_key=True)
    group = Column(String(40))
    priority = Column(BigInteger(), nullable=False)
    name = Column(String(155), nullable=False)
    shortname = Column(String(155), nullable=False)
    annex_I_comments = Column("annex_i_comments", String(30))
    marine = Column(BigInteger())
    nameheader = Column(String(155), nullable=False)


class PhotoHabitat(Base):
    __tablename__ = "photo_habitats"

    id = Column(BigInteger(), primary_key=True)
    habitatcode = Column(String(4), nullable=False, default="")
    description = Column(String(4096))
    photographer = Column(String(64))
    location = Column(String(64))
    content_type = Column(String(32))
    picture_date = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sql_text("CURRENT_TIMESTAMP")
    )
    picture_data = Column(LargeBinary)
    thumbnail = Column(LargeBinary)
    user = Column(String(50), nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class PhotoSpecy(Base):
    __tablename__ = "photo_species"

    id = Column(BigInteger(), primary_key=True)
    assessment_speciesname = Column(String(60), nullable=False, default="")
    description = Column(String(255))
    photographer = Column(String(64))
    location = Column(String(64))
    karma = Column(SmallInteger(), nullable=False, default=0)
    content_type = Column(String(32))
    picture_date = Column(TIMESTAMP(timezone=True))
    picture_data = Column(LargeBinary)
    thumbnail = Column(LargeBinary)
    user = Column(String(50), nullable=False, default="")

    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


roles_users = db.Table(
    "roles_users",
    db.Column(
        "registered_users_user",
        db.String(50),
        db.ForeignKey(USER_ID_FK),
    ),
    db.Column("role_id", BigInteger(), db.ForeignKey("roles.id")),
)


class RegisteredUser(Base, UserMixin):
    __tablename__ = "registered_users"

    id = Column("user", String(50), primary_key=True)
    fs_uniquifier = Column(String(255), unique=True, nullable=False)
    name = Column(String(255))
    institution = Column(String(45))
    abbrev = Column(String(10))
    MS = Column("ms", String(255))
    email = Column(String(255))
    qualification = Column(String(255))
    account_date = Column(String(100), nullable=False)
    show_assessment = Column(Boolean, nullable=False, default=True)
    # unticked by an admin: the user cannot log in and is logged out
    active = Column(Boolean, nullable=False, default=True, server_default=sql_text("true"))
    confirmed_at = db.Column(TIMESTAMP(timezone=True))
    is_ldap = db.Column(Boolean, nullable=False, default=False)
    roles = db.relationship(
        "Role",
        secondary=roles_users,
        backref=db.backref("users", lazy="dynamic"),
    )
    # argon2 hashes are ~100 chars; NULL for EIONET (LDAP) users
    password = db.Column(String(255))

    def has_role(self, role):
        return role in [r.name for r in self.roles]

    @staticmethod
    def try_login(username, password):
        if not password:
            # A bind with an empty password is an "unauthenticated bind",
            # which many LDAP servers accept as a successful anonymous login
            raise ldap.INVALID_CREDENTIALS()
        conn = get_ldap_connection()
        user_dn = "uid=%s,ou=Users,o=EIONET,l=Europe" % ldap.dn.escape_dn_chars(
            username
        )
        conn.simple_bind_s(user_dn, password)

    @property
    def is_authenticated(self):
        return True

    @property
    def is_active(self):
        return bool(self.active)

    @property
    def is_anonymous(self):
        return False

    def get_id(self):
        # Kept in the session cookie. It changes when the password changes or
        # the account is deactivated, which ends the user's other sessions.
        return self.fs_uniquifier

    def rotate_session_id(self):
        self.fs_uniquifier = uuid.uuid4().hex

    def __str__(self):
        return self.name or self.id


def _persistent(target):
    return sqlalchemy.inspect(target).persistent


@sqlalchemy.event.listens_for(RegisteredUser.password, "set", active_history=True)
def _password_changed(target, value, oldvalue, initiator):
    if _persistent(target) and value != oldvalue:
        target.rotate_session_id()


@sqlalchemy.event.listens_for(RegisteredUser.active, "set", active_history=True)
def _active_changed(target, value, oldvalue, initiator):
    if _persistent(target) and not value and oldvalue:
        target.rotate_session_id()


class Role(Base, RoleMixin):
    __tablename__ = "roles"

    id = db.Column(BigInteger(), primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.String(255), nullable=False, unique=True)


t_restricted_habitats = Table(
    "restricted_habitats",
    metadata,
    Column("habitatcode", String(4)),
    Column("eu_country_code", String(2), nullable=False, default=""),
    Column("show_data", db.Integer),
    Column("ext_dataset_id", ForeignKey(DATASET_ID_FK)),
)


t_restricted_species = Table(
    "restricted_species",
    metadata,
    Column("assessment_speciesname", String(60), nullable=False, default=""),
    Column("eu_country_code", String(2), nullable=False, default=""),
    Column("show_data", db.Integer),
    Column("ext_dataset_id", ForeignKey(DATASET_ID_FK)),
)


t_species_group = Table(
    "species_group",
    metadata,
    Column("assessment_speciesname", String(60)),
    Column("group", String(21)),
)


class SpeciesManualAssessment(Base):
    __tablename__ = "species_manual_assessment"

    MS = Column("ms", String(4), primary_key=True, nullable=False, default=DEFAULT_MS)
    region = Column(String(4), primary_key=True, nullable=False)
    assessment_speciesname = Column(String(60), primary_key=True, nullable=False)
    range_surface_area = Column(String(23))
    range_trend = Column(String(3))
    range_yearly_magnitude = Column(String(23))
    complementary_favourable_range = Column(String(23))
    complementary_favourable_range_q = Column(String(2))
    derived_perc_range_FRR = Column(String(100))
    derived_population_size_trend_magnitude = Column(String(23))
    derived_perc_population_FRP = Column(String(100))
    population_size = Column(String(23))
    population_size_unit = Column(String(6))
    population_minimum_size = Column(String(23))
    population_maximum_size = Column(String(23))
    population_best_value = Column(String(23))
    population_unit = Column(String(20))
    population_trend = Column(String(3))
    population_yearly_magnitude = Column(String(23))
    complementary_favourable_population = Column(String(23))
    complementary_favourable_population_q = Column(String(2))
    complementary_favourable_population_unit = Column(String(20))
    habitat_surface_area = Column(String(23))
    habitat_trend = Column(String(3))
    complementary_suitable_habitat = Column(String(23))
    method_range = Column(String(3))
    conclusion_range = Column(String(2))
    method_population = Column(String(3))
    conclusion_population = Column(String(2))
    method_habitat = Column(String(3))
    conclusion_habitat = Column(String(2))
    method_future = Column(String(3))
    future_range = Column(String(20))
    future_population = Column(String(20))
    future_habitat = Column(String(20))
    conclusion_future = Column(String(2))
    method_assessment = Column(String(3))
    conclusion_assessment = Column(String(2))
    conclusion_assessment_trend = Column(String(10))
    conclusion_assessment_prev = Column(String(3))
    conclusion_assessment_trend_prev = Column(String(20))
    conclusion_assessment_change = Column(String(10))
    conclusion_assessment_trend_change = Column(String(20))
    method_target1 = Column(String(3))
    conclusion_target1 = Column(String(3))
    backcasted_2007 = Column(String(4))

    user_id = Column("user", String(50), primary_key=True, nullable=False, default="")
    last_update = Column(String(16))
    deleted = Column("deleted_record", Boolean)
    decision = Column(String(3))
    user_decision_id = Column("user_decision", String(50))
    last_update_decision = Column(String(16))
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )

    user = relationship(
        "RegisteredUser",
        primaryjoin="SpeciesManualAssessment.user_id==RegisteredUser.id",
        foreign_keys=user_id,
    )
    user_decision = relationship(
        "RegisteredUser",
        primaryjoin="SpeciesManualAssessment.user_decision_id==RegisteredUser.id",
        foreign_keys=user_decision_id,
    )
    dataset = relationship(Dataset)

    def comments_count_read(self, user):
        if not self.comments or not user:
            return 0

        return (
            db.session.query(Comment.id)
            .join(t_comments_read)
            .filter(Comment.assessment_speciesname == self.assessment_speciesname)
            .filter(Comment.region == self.region)
            .filter(Comment.MS == self.MS)
            .filter(Comment.user_id == self.user_id)
            .filter(Comment.dataset_id == self.dataset_id)
            .filter(t_comments_read.c.reader_user_id == user)
            .filter(or_(Comment.deleted.is_(False), Comment.deleted.is_(None)))
            .count()
        )

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname

    @subject.setter
    def subject(self, value):
        self.assessment_speciesname = value

    def undeleted_comments(self, user_id):
        if not user_id:
            user = None
        else:
            user = RegisteredUser.query.filter_by(id=user_id).first()
        return [
            c
            for c in self.comments
            if not c.deleted
            or c.author_id == user_id
            or (user and user.has_role("admin"))
        ]


t_species_name = Table(
    "species_name",
    metadata,
    Column("priority", String(1)),
    Column("assessment_speciesname", String(60)),
)


class Wiki(Base):
    __tablename__ = "wiki"

    id = Column(BigInteger(), primary_key=True)
    region_code = Column("region", String(4), nullable=False)
    assessment_speciesname = Column(String(60))
    habitatcode = Column(String(4))

    dataset_id = Column("ext_dataset_id", ForeignKey(DATASET_ID_FK), nullable=True)

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname or self.habitatcode


class WikiChange(Base):
    __tablename__ = "wiki_changes"

    id = Column(BigInteger(), primary_key=True)
    wiki_id = Column(ForeignKey("wiki.id"), nullable=False)
    body = Column(Text)
    editor = Column(String(60), nullable=False)
    revised = Column(Boolean)
    changed = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sql_text("CURRENT_TIMESTAMP")
    )
    active = Column(Boolean, default=False)
    dataset_id = Column("ext_dataset_id", ForeignKey(DATASET_ID_FK), nullable=False)
    dataset = relationship(Dataset)
    wiki = relationship(
        "Wiki",
        primaryjoin="and_(WikiChange.wiki_id==Wiki.id,"
        "WikiChange.dataset_id==Wiki.dataset_id)",
        foreign_keys=[wiki_id, dataset_id],
        overlaps="dataset",
        backref=db.backref("changes", lazy="dynamic", overlaps="dataset"),
    )


t_wiki_comments_read = Table(
    "wiki_comments_read",
    metadata,
    Column("comment_id", ForeignKey("wiki_comments.id")),
    Column("reader_id", String(60), ForeignKey(USER_ID_FK)),
)


class WikiComment(Base):
    __tablename__ = "wiki_comments"

    id = Column(BigInteger(), primary_key=True)
    wiki_id = Column(ForeignKey("wiki.id"), nullable=False)
    comment = Column(Text, nullable=False)
    author_id = Column("author", String(60), nullable=False)
    deleted = Column(Boolean)
    posted = Column(
        TIMESTAMP(timezone=True),
        server_default=sql_text("CURRENT_TIMESTAMP"),
    )
    dataset_id = Column("ext_dataset_id", ForeignKey(DATASET_ID_FK), nullable=False)

    wiki = relationship(
        "Wiki",
        primaryjoin="and_(WikiComment.wiki_id==Wiki.id,"
        "WikiComment.dataset_id==Wiki.dataset_id)",
        foreign_keys=[wiki_id, dataset_id],
        backref="comments",
    )

    author = relationship(
        "RegisteredUser",
        primaryjoin="WikiComment.author_id==RegisteredUser.id",
        foreign_keys=author_id,
    )

    readers = relationship(
        "RegisteredUser",
        secondary=t_wiki_comments_read,
        backref="read_comments",
    )

    def read_for(self, user):
        return user in self.readers or user == self.author


class WikiTrail(Base):
    __tablename__ = "wiki_trail"

    id = Column(BigInteger(), primary_key=True)
    region_code = Column("region", String(4), nullable=False)
    assessment_speciesname = Column(String(60))
    habitatcode = Column(String(4))
    dataset_id = Column("ext_dataset_id", ForeignKey(DATASET_ID_FK), nullable=False)

    region = relationship(
        "EtcDicBiogeoreg",
        primaryjoin="and_(WikiTrail.region_code==EtcDicBiogeoreg.reg_code,"
        "WikiTrail.dataset_id==EtcDicBiogeoreg.dataset_id)",
        foreign_keys=[region_code, dataset_id],
    )

    @hybrid_property
    def subject(self):
        return self.assessment_speciesname or self.habitatcode


class WikiTrailChange(Base):
    __tablename__ = "wiki_trail_changes"

    id = Column(BigInteger(), primary_key=True)
    wiki_id = Column(ForeignKey("wiki_trail.id"), nullable=False)
    body = Column(Text)
    editor = Column(String(60), nullable=False)
    changed = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=sql_text("CURRENT_TIMESTAMP")
    )
    active = Column(Boolean, default=False)
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
    )
    dataset = relationship(Dataset)
    wiki = relationship(
        "WikiTrail",
        primaryjoin="and_(WikiTrailChange.wiki_id==WikiTrail.id,"
        "WikiTrailChange.dataset_id==WikiTrail.dataset_id)",
        foreign_keys=[wiki_id, dataset_id],
        overlaps="dataset",
        backref="changes",
    )


class WikiTrailComment(Base):
    __tablename__ = "wiki_trail_comments"

    id = Column(BigInteger(), primary_key=True)
    wiki_id = Column(ForeignKey("wiki_trail.id"), nullable=False)
    comment = Column(Text, nullable=False)
    author = Column(String(60), nullable=False)
    deleted = Column(Boolean)
    posted = Column(
        TIMESTAMP(timezone=True),
        server_default=sql_text("CURRENT_TIMESTAMP"),
    )

    dataset_id = Column("ext_dataset_id", ForeignKey(DATASET_ID_FK), nullable=False)

    wiki = relationship(
        "WikiTrail",
        primaryjoin="and_(WikiTrailComment.wiki_id==WikiTrail.id,"
        "WikiTrailComment.dataset_id==WikiTrail.dataset_id)",
        foreign_keys=[wiki_id, dataset_id],
        backref="comments",
    )


t_wiki_trail_comments_read = Table(
    "wiki_trail_comments_read",
    metadata,
    Column("comment_id", ForeignKey("wiki_trail_comments.id")),
    Column("reader_id", String(60)),
)


class Config(Base):
    __tablename__ = "config"

    id = Column(BigInteger(), primary_key=True)
    start_date = Column(db.Date)
    end_date = Column(db.Date)
    admin_email = Column(db.String(255))
    default_dataset_id = Column(BigInteger(), default=1)
    default_public_dataset_id = Column(BigInteger(), default=1)
    latest_dataset_public_view_enabled = Column(Boolean, default=False)


class LuSpeciesManual2007(Base):
    __tablename__ = "lu_species_manual_assessments_2007"

    subject = Column("assessment_speciesname", String(60), primary_key=True)
    region = Column(String(4), primary_key=True)
    conclusion_assessment = Column(String(2), nullable=True)
    conclusion_assessment_prev = Column(
        String(3), nullable=True
    )  # used for period 2013
    conclusion_assessment_trend_prev = Column(
        String(20), nullable=True
    )  # used for period 2013
    backcasted_2007 = Column(String(4), nullable=True)  # used for period 2013
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


class LuHabitatManual2007(Base):
    __tablename__ = "lu_habitattypes_manual_assessments_2007"

    subject = Column("habitatcode", String(50), primary_key=True)
    region = Column(String(4), primary_key=True)
    conclusion_assessment = Column(String(2), nullable=True)  # used for period 2007
    conclusion_assessment_prev = Column(
        String(3), nullable=True
    )  # used for period 2013
    conclusion_assessment_trend_prev = Column(
        String(20), nullable=True
    )  # used for period 2013
    backcasted_2007 = Column(String(4), nullable=True)  # used for period 2013
    dataset_id = Column(
        "ext_dataset_id",
        ForeignKey(DATASET_ID_FK),
        primary_key=True,
    )


restricted_species_2013 = Table(
    "restricted_species_2013",
    metadata,
    Column("eu_country_code", String(2), nullable=False),
    Column("speciescode", String(20), nullable=False),
)
