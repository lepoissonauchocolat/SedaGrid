from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.configuration import get_application_settings
from app.database.models import Base

alembic_configuration = context.config

if alembic_configuration.config_file_name is not None:
    fileConfig(alembic_configuration.config_file_name)

if not alembic_configuration.get_main_option("sqlalchemy.url"):
    application_settings = get_application_settings()
    alembic_configuration.set_main_option(
        "sqlalchemy.url",
        application_settings.get_resolved_database_url(),
    )

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    database_url = alembic_configuration.get_main_option("sqlalchemy.url")
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration_section = alembic_configuration.get_section(
        alembic_configuration.config_ini_section,
        {},
    )
    connectable_engine = engine_from_config(
        configuration_section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable_engine.connect() as database_connection:
        context.configure(
            connection=database_connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
