from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from app.configuration import ApplicationSettings, resolve_repository_root_directory
from app.launcher import run_self_check
from app.main import create_application


def test_docker_compose_declares_required_services_volumes_and_healthchecks() -> None:
    repository_root = resolve_repository_root_directory()
    compose_path = repository_root / "docker-compose.yml"
    compose_bytes = compose_path.read_bytes()
    assert b"\r\n" not in compose_bytes

    compose_spec = yaml.safe_load(compose_bytes.decode("utf-8"))
    assert isinstance(compose_spec, dict)

    services = compose_spec["services"]
    assert {"postgres", "backend", "frontend"}.issubset(services.keys())

    backend_service = services["backend"]
    backend_volumes = set(backend_service["volumes"])
    assert "./models:/workspace/models" in backend_volumes
    assert "./storage:/workspace/storage" in backend_volumes

    backend_environment = backend_service["environment"]
    assert "DATABASE_URL" in backend_environment
    assert "postgresql+psycopg://" in backend_environment["DATABASE_URL"]
    assert "SOFA_CHECKPOINT_PATH" in backend_environment
    assert "SOFA_DICTIONARY_PATH" in backend_environment
    assert "SOFA_REPO_PATH" in backend_environment
    assert "MFA_TURKISH_G2P_MODEL_PATH" in backend_environment

    assert "healthcheck" in services["postgres"]
    assert backend_service["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert services["frontend"]["depends_on"]["backend"]["condition"] == "service_healthy"


def test_backend_and_frontend_dockerfiles_are_multistage_and_non_root() -> None:
    repository_root = resolve_repository_root_directory()
    backend_dockerfile_path = repository_root / "backend" / "Dockerfile"
    frontend_dockerfile_path = repository_root / "frontend" / "Dockerfile"
    entrypoint_path = repository_root / "backend" / "docker-entrypoint.sh"
    nginx_config_path = repository_root / "frontend" / "nginx.conf"

    for artifact_path in (
        backend_dockerfile_path,
        frontend_dockerfile_path,
        entrypoint_path,
        nginx_config_path,
    ):
        assert artifact_path.is_file()
        assert b"\r\n" not in artifact_path.read_bytes()

    backend_dockerfile = backend_dockerfile_path.read_text(encoding="utf-8")
    assert backend_dockerfile.count("FROM ") >= 2
    assert "ffmpeg" in backend_dockerfile
    assert "libsndfile1" in backend_dockerfile
    assert "USER sedagrid" in backend_dockerfile
    assert "HEALTHCHECK" in backend_dockerfile

    entrypoint_content = entrypoint_path.read_text(encoding="utf-8")
    assert "alembic upgrade head" in entrypoint_content
    assert "exec uvicorn app.main:application" in entrypoint_content

    frontend_dockerfile = frontend_dockerfile_path.read_text(encoding="utf-8")
    assert frontend_dockerfile.count("FROM ") >= 2
    assert "nginxinc/nginx-unprivileged" in frontend_dockerfile
    assert "HEALTHCHECK" in frontend_dockerfile

    nginx_config = nginx_config_path.read_text(encoding="utf-8")
    assert "proxy_pass http://backend:8000;" in nginx_config
    assert "X-Content-Type-Options" in nginx_config
    assert "try_files $uri $uri/ /index.html;" in nginx_config


def test_readme_documents_wsl2_and_docker_compose_execution() -> None:
    repository_root: Path = resolve_repository_root_directory()
    readme_path = repository_root / "README.md"
    assert readme_path.is_file()
    readme_bytes = readme_path.read_bytes()
    assert b"\r\n" not in readme_bytes

    readme_text = readme_bytes.decode("utf-8")
    assert "WSL2" in readme_text
    assert "docker compose up --build" in readme_text
    assert "alembic upgrade head" in readme_text
    assert "transcriptions.csv" in readme_text
    assert ".TextGrid" in readme_text


def test_release_workflow_builds_linux_and_windows_binaries() -> None:
    repository_root = resolve_repository_root_directory()
    workflow_path = repository_root / ".github" / "workflows" / "release.yml"
    assert workflow_path.is_file()
    workflow_bytes = workflow_path.read_bytes()
    assert b"\r\n" not in workflow_bytes

    workflow_spec = yaml.safe_load(workflow_bytes.decode("utf-8"))
    jobs = workflow_spec["jobs"]
    assert {"verify", "build_binaries", "publish_release"}.issubset(jobs.keys())
    matrix_operating_systems = {
        entry["os"] for entry in jobs["build_binaries"]["strategy"]["matrix"]["include"]
    }
    assert matrix_operating_systems == {"ubuntu-latest", "windows-latest"}


def test_launcher_self_check_and_bundled_frontend_static_serving(
    tmp_path: Path,
) -> None:
    assert run_self_check() == 0

    fake_dist_directory = tmp_path / "frontend_dist"
    (fake_dist_directory / "assets").mkdir(parents=True)
    (fake_dist_directory / "index.html").write_text(
        "<!doctype html><html><body>SedaGrid SPA</body></html>",
        encoding="utf-8",
    )
    (fake_dist_directory / "assets" / "app.js").write_text(
        "console.log('sedagrid');",
        encoding="utf-8",
    )

    settings = ApplicationSettings(
        database_url=f"sqlite:///{tmp_path / 'storage' / 'static.db'}",
        storage_root_path=str(tmp_path / "storage"),
        models_root_path=str(tmp_path / "models"),
        frontend_dist_path=str(fake_dist_directory),
    )
    fastapi_application = create_application(settings)

    with TestClient(fastapi_application) as client:
        root_response = client.get("/")
        assert root_response.status_code == 200
        assert "SedaGrid SPA" in root_response.text

        asset_response = client.get("/assets/app.js")
        assert asset_response.status_code == 200
        assert "sedagrid" in asset_response.text

        spa_route_response = client.get("/projects/42")
        assert spa_route_response.status_code == 200
        assert "SedaGrid SPA" in spa_route_response.text

        missing_api_response = client.get("/api/does-not-exist")
        assert missing_api_response.status_code == 404
