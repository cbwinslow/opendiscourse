"""Alembic environment for adopted SQLModel-owned schemas."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from opendiscourse_research.config import settings
from opendiscourse_research.models import acs_area, bls_series, catalog, cfr, core, decennial_area, executive_business, federal_register, fec_individual, housing_survey, ingest, laws, local_unemployment, national_statistics, openstates, published_dataset, stage, survey_records, test_counties, treasury, usc  # noqa: F401 - register metadata
from sqlmodel import SQLModel

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.replace("postgresql://", "postgresql+psycopg://", 1),
)
target_metadata = SQLModel.metadata


def include_name(name: str | None, type_: str, parent_names: dict[str, str]) -> bool:
    """Reflect only schemas explicitly adopted by Alembic."""
    if type_ == "schema":
        return name in {"catalog", "core", "fact", "ingest", "stage", "treasury"}
    return True


def include_object(object_: object, name: str | None, type_: str, reflected: bool, compare_to: object | None) -> bool:
    """Keep cross-schema reference stubs and unrelated reflected tables out."""
    if getattr(object_, "info", {}).get("alembic_exclude", False):
        return False
    # PostgreSQL normalizes immutable FTS/trigram/expression indexes when
    # reflecting them, while migration-managed search/lookup indexes are
    # verified by dedicated migration tests rather than SQLModel metadata.
    if type_ == "index" and name in {
        "resource_fts_idx",
        "person_full_name_trgm_idx",
        "organization_name_trgm_idx",
        "bill_title_trgm_idx",
        "bill_title_fts_idx",
        "bill_identifier_lookup_idx",
        "person_identifier_person_id_idx",
        "person_identifier_external_id_idx",
        "organization_identifier_org_id_idx",
        "organization_identifier_external_id_idx",
        "bill_action_bill_id_idx",
    }:
        return False
    # Year partitions of a modeled partitioned table (fact.acs_table_row_2024 ...)
    # are created by migrations, not modeled one by one.
    if type_ == "table" and name and name.startswith(("acs_table_row_", "federal_award_year_", "acs_pums_person_", "acs_pums_housing_")) and name[-4:].isdigit():
        return False
    return True


def run_migrations_offline() -> None:
    """Generate migration SQL without a database connection."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run catalog migrations against the configured PostgreSQL database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            include_object=include_object,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
