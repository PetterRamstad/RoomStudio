from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services.room_store import RoomStore  # noqa: E402

LIST_SEPARATOR = ";"


def _optional_number(row: dict[str, Any], key: str) -> float | None:
    raw = str(row.get(key, "") or "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{key} must be a number when supplied.") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{key} must be a finite positive number.")
    return value


def _optional_price(row: dict[str, Any]) -> float | None:
    raw = str(row.get("price", "") or "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError("price must be a number when supplied.") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError("price must be finite and non-negative.")
    return value


def _parse_bool(value: Any, field: str, default: bool = False) -> bool:
    raw = str(value if value is not None else "").strip().lower()
    if not raw:
        return default
    if raw in {"true", "1", "yes", "y"}:
        return True
    if raw in {"false", "0", "no", "n"}:
        return False
    raise ValueError(f"{field} must be true or false.")


def _parse_tags(value: Any) -> list[str]:
    return list(dict.fromkeys(
        part.strip() for part in str(value or "").split(LIST_SEPARATOR) if part.strip()
    ))


def _validated_http_url(value: Any, field: str) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{field} must use an HTTP or HTTPS URL.")
    return raw


def parse_catalog_row(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize a CSV row to the RoomStore product contract without writing it."""
    product_id = str(row.get("id", "") or "").strip()
    name = str(row.get("name", "") or "").strip()
    category = str(row.get("category", "") or "").strip().lower()
    source = str(row.get("source", "") or "").strip()
    if not product_id or not name or not category or not source:
        raise ValueError("id, name, category, and source are required.")

    dimensions = {
        "widthMm": _optional_number(row, "widthMm"),
        "heightMm": _optional_number(row, "heightMm"),
        "depthMm": _optional_number(row, "depthMm"),
    }
    dimensions_verified = _parse_bool(row.get("dimensionsVerified"), "dimensionsVerified")
    if dimensions_verified and any(dimensions[key] is None for key in ("widthMm", "heightMm", "depthMm")):
        raise ValueError("All three dimensions must be supplied before dimensionsVerified can be true.")

    currency = str(row.get("currency", "") or "").strip().upper() or None
    if currency and (len(currency) > 8 or not currency.isalpha()):
        raise ValueError("currency must be a short alphabetic code such as EUR or NOK.")

    return {
        "id": product_id,
        "name": name,
        "category": category,
        "source": source,
        "productUrl": _validated_http_url(row.get("productUrl"), "productUrl"),
        "imageUrl": _validated_http_url(row.get("imageUrl"), "imageUrl"),
        "attribution": str(row.get("attribution", "") or "").strip() or None,
        "dimensions": dimensions,
        "dimensionsVerified": dimensions_verified,
        "styleTags": _parse_tags(row.get("styleTags")),
        "colorMaterial": [tag.lower() for tag in _parse_tags(row.get("colorMaterial"))],
        "price": _optional_price(row),
        "currency": currency,
        "enabled": _parse_bool(row.get("enabled"), "enabled", default=True),
    }


def import_rows(store: RoomStore, rows: list[dict[str, Any]], apply: bool = False) -> dict[str, Any]:
    report: dict[str, Any] = {"dryRun": not apply, "total": len(rows), "valid": 0, "created": 0,
                              "skipped": 0, "errors": []}
    seen_ids: set[str] = set()
    for line_number, row in enumerate(rows, start=2):
        try:
            product = parse_catalog_row(row)
            product_id = product["id"]
            if product_id in seen_ids:
                report["skipped"] += 1
                report["errors"].append({"line": line_number, "id": product_id,
                                         "error": "Duplicate product ID in this CSV; first row retained."})
                continue
            seen_ids.add(product_id)
            if store.get_product(product_id) is not None:
                report["skipped"] += 1
                continue
            report["valid"] += 1
            if apply:
                store.add_product(product)
                report["created"] += 1
        except (ValueError, TypeError, OverflowError) as exc:
            report["errors"].append({"line": line_number, "id": str(row.get("id", "") or ""),
                                     "error": str(exc)})
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate or import a sourced furniture catalog CSV into RoomStudio's local SQLite store."
    )
    parser.add_argument("csv_file", type=Path, help="CSV file encoded as UTF-8")
    parser.add_argument("--apply", action="store_true",
                        help="Write valid new products. Without this flag the script only validates/dry-runs.")
    parser.add_argument("--db-path", type=Path, default=None,
                        help="Optional SQLite path; defaults to ROOMSTUDIO_DB_PATH or data/roomstudio.sqlite3.")
    parser.add_argument("--artifact-root", type=Path, default=None,
                        help="Optional artifact root; defaults to ROOMSTUDIO_ARTIFACT_ROOT or outputs/roomstudio.")
    args = parser.parse_args()

    if not args.csv_file.is_file():
        parser.error(f"Catalog CSV does not exist: {args.csv_file}")
    try:
        with args.csv_file.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"id", "name", "category", "source"}
            columns = set(reader.fieldnames or [])
            missing = sorted(required - columns)
            if missing:
                parser.error("CSV is missing required headers: " + ", ".join(missing))
            rows = list(reader)
        store = RoomStore(args.db_path, args.artifact_root)
        report = import_rows(store, rows, apply=args.apply)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1 if report["errors"] else 0
    except (OSError, UnicodeError, csv.Error) as exc:
        print(f"Could not read catalog CSV: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
