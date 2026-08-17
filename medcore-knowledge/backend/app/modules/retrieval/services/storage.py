from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.governance.models.document import StoredFile
from app.modules.retrieval.services.magic import sniff_mime


def storage_key(facility_id: int, sha256: str) -> str:
    return f"{facility_id}/{sha256[:2]}/{sha256[2:4]}/{sha256}"


def write_bytes(facility_id: int, sha256: str, data: bytes) -> str:
    settings = get_settings()
    key = storage_key(facility_id, sha256)
    path = settings.storage_path / key
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(data)
    return key.replace("\\", "/")


def read_bytes(key: str) -> bytes:
    settings = get_settings()
    path = settings.storage_path / Path(key)
    return path.read_bytes()


def absolute_path(key: str) -> Path:
    settings = get_settings()
    return settings.storage_path / Path(key)


def put_file(
    db: Session,
    *,
    facility_id: int,
    user_id: int | None,
    data: bytes,
    filename: str | None,
    declared_mime: str | None,
) -> StoredFile:
    digest = hashlib.sha256(data).hexdigest()
    existing = (
        db.query(StoredFile)
        .filter(StoredFile.facility_id == facility_id, StoredFile.sha256 == digest)
        .first()
    )
    if existing:
        return existing
    mime = sniff_mime(data, declared_mime, filename)
    key = write_bytes(facility_id, digest, data)
    stored = StoredFile(
        facility_id=facility_id,
        sha256=digest,
        byte_size=len(data),
        mime_type=mime,
        declared_mime_type=declared_mime,
        original_filename=filename,
        storage_key=key,
        scan_status="not_scanned",
        uploaded_by=user_id,
    )
    db.add(stored)
    db.flush()
    return stored
