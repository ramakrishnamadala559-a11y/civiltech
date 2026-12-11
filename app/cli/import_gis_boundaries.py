"""CLI to import authoritative licensed Andhra Pradesh GeoJSON boundaries."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.db.session import get_session_factory
from app.services.gis_service import import_geojson_boundaries


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import authoritative licensed GeoJSON boundaries into CivicPulse AI"
    )
    parser.add_argument("--file", required=True, help="Path to GeoJSON FeatureCollection file")
    parser.add_argument("--dataset-name", required=True, help="Dataset name")
    parser.add_argument("--source-name", required=True, help="Authoritative government source")
    parser.add_argument("--license-name", required=True, help="License identifier/reference")
    parser.add_argument(
        "--authoritative",
        action="store_true",
        help="Mark dataset as authoritative licensed government boundary data",
    )
    parser.add_argument("--notes", default=None, help="Optional import notes")
    args = parser.parse_args()

    payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        imp = import_geojson_boundaries(
            db,
            dataset_name=args.dataset_name,
            source_name=args.source_name,
            license_name=args.license_name,
            is_authoritative=args.authoritative,
            feature_collection=payload,
            actor=None,
            notes=args.notes,
        )
        print(
            json.dumps(
                {
                    "import_id": str(imp.id),
                    "feature_count": imp.feature_count,
                    "is_authoritative": imp.is_authoritative,
                    "sha256": imp.file_sha256,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
