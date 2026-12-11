"""Tests for CLI tools and production configuration validation guards."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import create_super_admin, import_gis_boundaries, run_sla_worker
from app.core.config import Settings
from app.db.models.jurisdiction import GISDatasetImport, Jurisdiction
from app.db.models.user import User


def test_production_config_guards() -> None:
    # Production rejects debug=True, insecure secrets, sqlite, or missing FIELD_ENCRYPTION_KEY
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=True,
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            jwt_secret_key="x" * 40,
            hmac_secret_key="y" * 40,
            field_encryption_key="z" * 44,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            database_url="sqlite:///./prod.db",
            jwt_secret_key="x" * 40,
            hmac_secret_key="y" * 40,
            field_encryption_key="z" * 44,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            jwt_secret_key="REPLACE_WITH_MIN_32_CHAR_CRYPTOGRAPHIC_RANDOM_SECRET",
            hmac_secret_key="y" * 40,
            field_encryption_key="z" * 44,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            jwt_secret_key="x" * 40,
            hmac_secret_key="y" * 40,
            field_encryption_key="",
        )

    valid_prod = Settings(
        app_env="production",
        debug=False,
        database_url="postgresql+psycopg://u:p@localhost:5432/db",
        jwt_secret_key="x" * 40,
        hmac_secret_key="y" * 40,
        field_encryption_key="z" * 44,
    )
    assert valid_prod.is_postgres is True


def test_cli_create_super_admin_import_gis_and_sla_worker(
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    # 1. create_super_admin CLI (rejects weak password, succeeds on strong password)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "create_super_admin",
            "--email",
            "cli.admin@ap.gov.in",
            "--full-name",
            "CLI Super Admin",
            "--password",
            "weak",
        ],
    )
    with pytest.raises(SystemExit):
        create_super_admin.main()

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "create_super_admin",
            "--email",
            "cli.admin@ap.gov.in",
            "--full-name",
            "CLI Super Admin",
            "--phone",
            "+919800009999",
            "--password",
            "CliSuperAdmin@2026!",
        ],
    )
    create_super_admin.main()
    created = db_session.execute(
        select(User).where(User.email == "cli.admin@ap.gov.in")
    ).scalar_one()
    assert created.role == "SUPER_ADMIN"

    # 2. import_gis_boundaries CLI
    geo_file = tmp_path / "mandal.geojson"
    geo_file.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "code": "AP-GNT-M1",
                            "name": "Tenali Mandal",
                            "level": "MANDAL",
                            "parent_code": "AP-GNT",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [80.60, 16.20],
                                    [80.68, 16.20],
                                    [80.68, 16.28],
                                    [80.60, 16.28],
                                    [80.60, 16.20],
                                ]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "import_gis_boundaries",
            "--file",
            str(geo_file),
            "--dataset-name",
            "Guntur Mandal Test",
            "--source-name",
            "TEST_SOURCE",
            "--license-name",
            "TEST_LICENSE",
        ],
    )
    import_gis_boundaries.main()
    mandal = db_session.execute(
        select(Jurisdiction).where(Jurisdiction.code == "AP-GNT-M1")
    ).scalar_one()
    assert mandal.level == "MANDAL"
    assert db_session.execute(select(GISDatasetImport)).scalars().all()

    # 3. run_sla_worker --once
    monkeypatch.setattr(sys, "argv", ["run_sla_worker", "--once"])
    run_sla_worker.main()
    out = capsys.readouterr().out
    assert "checked" in out
    assert "evidence_purged" in out


def test_vercel_temp_paths_and_pyproject_packaging(monkeypatch: pytest.MonkeyPatch) -> None:
    import tomllib

    data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert any(d.startswith("fastapi") for d in deps)
    assert data["tool"]["setuptools"]["packages"]["find"]["include"] == ["app*"]
    assert data["tool"]["vercel"]["entrypoint"] == "app.main:app"

    monkeypatch.setenv("VERCEL", "1")
    s_preview = Settings(app_env="development")
    assert s_preview.database_url.startswith("sqlite:///")
    assert "civicpulse_vercel.db" in s_preview.database_url
    assert "civicpulse_evidence" in s_preview.local_storage_dir

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            database_url="sqlite:///./prod.db",
            jwt_secret_key="x" * 40,
            hmac_secret_key="y" * 40,
            field_encryption_key="z" * 44,
        )
