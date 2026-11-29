import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path


def resolve_repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def normalize_platform_label() -> tuple[str, str]:
    system_name = platform.system().lower()
    machine_name = platform.machine().lower()
    if machine_name in {"amd64", "x86_64"}:
        architecture = "x86_64"
    elif machine_name in {"arm64", "aarch64"}:
        architecture = "arm64"
    else:
        architecture = machine_name
    if system_name.startswith("win"):
        return "windows", architecture
    if system_name == "darwin":
        return "macos", architecture
    return "linux", architecture


def compute_sha256_hex(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def archive_bundle_directory(
    bundle_directory: Path,
    archive_output_path: Path,
    operating_system: str,
) -> Path:
    archive_output_path.parent.mkdir(parents=True, exist_ok=True)
    if operating_system == "windows":
        with zipfile.ZipFile(
            archive_output_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
        ) as zip_archive:
            for item_path in sorted(bundle_directory.rglob("*")):
                if item_path.is_file():
                    relative_member = item_path.relative_to(bundle_directory.parent).as_posix()
                    zip_archive.write(item_path, arcname=relative_member)
        return archive_output_path

    with tarfile.open(archive_output_path, mode="w:gz") as tar_archive:
        tar_archive.add(bundle_directory, arcname=bundle_directory.name)
    return archive_output_path


def run_build(version_tag: str, skip_smoke_test: bool) -> Path:
    repository_root = resolve_repository_root()
    backend_directory = repository_root / "backend"
    frontend_dist_directory = repository_root / "frontend" / "dist"
    alembic_ini_path = backend_directory / "alembic.ini"
    alembic_directory = backend_directory / "alembic"
    launcher_script_path = backend_directory / "app" / "launcher.py"

    if not (frontend_dist_directory / "index.html").is_file():
        raise FileNotFoundError(
            f"Frontend build output was not found at {frontend_dist_directory}. "
            f"Run `cd frontend && npm run build` before building the release binary."
        )

    operating_system, architecture = normalize_platform_label()
    pyinstaller_data_separator = ";" if operating_system == "windows" else ":"
    build_work_directory = repository_root / "build" / "pyinstaller"
    dist_directory = repository_root / "dist"
    release_directory = dist_directory / "release"

    command_arguments = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "sedagrid",
        "--distpath",
        str(dist_directory),
        "--workpath",
        str(build_work_directory),
        "--specpath",
        str(build_work_directory),
        "--paths",
        str(backend_directory),
        "--add-data",
        f"{frontend_dist_directory}{pyinstaller_data_separator}frontend_dist",
        "--add-data",
        f"{alembic_ini_path}{pyinstaller_data_separator}.",
        "--add-data",
        f"{alembic_directory}{pyinstaller_data_separator}alembic",
        "--collect-all",
        "_soundfile_data",
        "--hidden-import",
        "soundfile",
        "--exclude-module",
        "scipy.signal.tests",
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "alembic",
        "--collect-submodules",
        "sqlalchemy",
        "--collect-submodules",
        "pydantic",
        "--collect-submodules",
        "pydantic_settings",
        "--collect-submodules",
        "fastapi",
        "--collect-submodules",
        "starlette",
        "--collect-submodules",
        "scipy.signal",
        "--hidden-import",
        "multipart",
        "--hidden-import",
        "python_multipart",
        "--hidden-import",
        "app.main",
        str(launcher_script_path),
    ]

    completed_build = subprocess.run(
        command_arguments,
        cwd=str(repository_root),
        check=False,
        shell=False,
    )
    if completed_build.returncode != 0:
        raise RuntimeError(
            f"PyInstaller build failed with exit code {completed_build.returncode}."
        )

    bundle_directory = dist_directory / "sedagrid"
    shutil.copy2(repository_root / ".env.example", bundle_directory / ".env.example")
    if (repository_root / "README.md").is_file():
        shutil.copy2(repository_root / "README.md", bundle_directory / "README.md")

    executable_name = "sedagrid.exe" if operating_system == "windows" else "sedagrid"
    executable_path = bundle_directory / executable_name
    if not executable_path.is_file():
        raise FileNotFoundError(f"Expected binary was not created at {executable_path}.")

    if not skip_smoke_test:
        smoke_result = subprocess.run(
            [str(executable_path), "--check"],
            cwd=str(bundle_directory),
            env=os.environ.copy(),
            check=False,
            shell=False,
        )
        if smoke_result.returncode != 0:
            raise RuntimeError(
                f"Binary self-check failed with exit code {smoke_result.returncode}."
            )

    cleaned_version = version_tag.strip() or "dev"
    archive_extension = "zip" if operating_system == "windows" else "tar.gz"
    archive_filename = (
        f"sedagrid-{cleaned_version}-{operating_system}-{architecture}.{archive_extension}"
    )
    archive_path = archive_bundle_directory(
        bundle_directory=bundle_directory,
        archive_output_path=release_directory / archive_filename,
        operating_system=operating_system,
    )
    checksum = compute_sha256_hex(archive_path)
    print(f"Release archive ready: {archive_path} (sha256={checksum})")
    return archive_path


def parse_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(
        description="Build standalone SedaGrid binary and release archive."
    )
    argument_parser.add_argument(
        "--version",
        default="v0.1.0",
        help="Version tag embedded in the output archive filename.",
    )
    argument_parser.add_argument(
        "--skip-smoke-test",
        action="store_true",
        help="Skip executing --check against the compiled binary.",
    )
    return argument_parser.parse_args()


if __name__ == "__main__":
    parsed_arguments = parse_arguments()
    run_build(
        version_tag=parsed_arguments.version,
        skip_smoke_test=parsed_arguments.skip_smoke_test,
    )
