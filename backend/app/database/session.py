from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from app.configuration import ApplicationSettings, get_application_settings


def configure_sqlite_connection(
    database_connection: DBAPIConnection,
    connection_record: ConnectionPoolEntry,
) -> None:
    del connection_record
    database_cursor = database_connection.cursor()
    database_cursor.execute("PRAGMA foreign_keys=ON")
    database_cursor.close()


def create_database_engine(database_url: str) -> Engine:
    connection_arguments: dict[str, bool] = {}
    if database_url.startswith("sqlite"):
        connection_arguments["check_same_thread"] = False
    database_engine = create_engine(
        database_url,
        connect_args=connection_arguments,
        future=True,
    )
    if database_url.startswith("sqlite"):
        event.listen(database_engine, "connect", configure_sqlite_connection)
    return database_engine


def create_session_factory(
    application_settings: ApplicationSettings | None = None,
) -> sessionmaker[Session]:
    resolved_settings = application_settings or get_application_settings()
    database_engine = create_database_engine(resolved_settings.get_resolved_database_url())
    return sessionmaker(
        bind=database_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


default_session_factory = create_session_factory()


def get_database_session() -> Generator[Session, None, None]:
    database_session = default_session_factory()
    try:
        yield database_session
    finally:
        database_session.close()
