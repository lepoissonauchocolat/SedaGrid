import argparse
import http.client
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig

from app.configuration import (
    ApplicationSettings,
    get_application_settings,
    is_frozen_executable,
    resolve_bundled_resources_directory,
)
from app.main import create_application


def resolve_alembic_paths() -> tuple[Path, Path]:
    if is_frozen_executable():
        bundled_root = resolve_bundled_resources_directory()
        return bundled_root / "alembic.ini", bundled_root / "alembic"
    backend_root = Path(__file__).resolve().parents[1]
    return backend_root / "alembic.ini", backend_root / "alembic"


def run_database_migrations(application_settings: ApplicationSettings) -> None:
    alembic_ini_path, alembic_scripts_directory = resolve_alembic_paths()
    alembic_configuration = AlembicConfig(str(alembic_ini_path))
    alembic_configuration.set_main_option(
        "script_location",
        str(alembic_scripts_directory),
    )
    alembic_configuration.set_main_option(
        "sqlalchemy.url",
        application_settings.get_resolved_database_url(),
    )
    alembic_command.upgrade(alembic_configuration, "head")


def open_browser_when_server_ready(
    host: str,
    port: int,
    timeout_seconds: float = 15.0,
) -> None:
    base_url = f"http://{host}:{port}"
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        connection = http.client.HTTPConnection(host, port, timeout=1.0)
        try:
            connection.request("GET", "/api/health")
            response = connection.getresponse()
            if response.status == 200:
                webbrowser.open(base_url)
                return
        except OSError:
            time.sleep(0.25)
        finally:
            connection.close()


def run_self_check() -> int:
    with tempfile.TemporaryDirectory(prefix="sedagrid_self_check_") as temporary_directory:
        temporary_root = Path(temporary_directory)
        check_storage = temporary_root / "storage"
        check_models = temporary_root / "models"
        check_database = check_storage / "self_check.db"
        check_settings = ApplicationSettings(
            database_url=f"sqlite:///{check_database}",
            storage_root_path=str(check_storage),
            models_root_path=str(check_models),
            mfa_g2p_use_mock=True,
            sofa_use_mock=True,
        )
        check_settings.ensure_runtime_directories()
        run_database_migrations(check_settings)
        fastapi_application = create_application(check_settings)
        openapi_paths = fastapi_application.openapi().get("paths", {})
        if "/api/health" not in openapi_paths:
            raise RuntimeError("Health route /api/health is not registered.")
        if is_frozen_executable():
            frontend_dist_directory = check_settings.get_frontend_dist_directory()
            if frontend_dist_directory is None:
                raise RuntimeError("Bundled frontend_dist directory was not found.")
            if not (frontend_dist_directory / "index.html").is_file():
                raise RuntimeError("Bundled frontend index.html was not found.")
    print("SedaGrid self-check passed.")
    return 0


def parse_cli_arguments(arguments: list[str] | None = None) -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(
        prog="sedagrid",
        description="Launch SedaGrid Turkish singing voice annotation workbench.",
    )
    argument_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Interface address to bind the local HTTP server.",
    )
    argument_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="TCP port to bind the local HTTP server.",
    )
    argument_parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the web browser on startup.",
    )
    argument_parser.add_argument(
        "--check",
        action="store_true",
        help="Run a startup and migration self-check, then exit.",
    )
    return argument_parser.parse_args(arguments)


def main(arguments: list[str] | None = None) -> int:
    parsed_arguments = parse_cli_arguments(arguments)
    if parsed_arguments.check:
        return run_self_check()

    get_application_settings.cache_clear()
    application_settings = get_application_settings()
    application_settings.ensure_runtime_directories()
    run_database_migrations(application_settings)

    fastapi_application = create_application(application_settings)
    base_url = f"http://{parsed_arguments.host}:{parsed_arguments.port}"
    print(f"SedaGrid running at {base_url}")

    if not parsed_arguments.no_browser:
        browser_thread = threading.Thread(
            target=open_browser_when_server_ready,
            args=(parsed_arguments.host, parsed_arguments.port),
            daemon=True,
        )
        browser_thread.start()

    uvicorn.run(
        fastapi_application,
        host=parsed_arguments.host,
        port=parsed_arguments.port,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
