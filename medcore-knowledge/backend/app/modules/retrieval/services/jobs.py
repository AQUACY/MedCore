from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.modules.governance.models.document import DocumentVersion
from app.shared.models.job import Job


def _now() -> datetime:
    return datetime.now(UTC)


def enqueue(
    db: Session,
    kind: str,
    version_id: int | None = None,
    extra: dict | None = None,
    *,
    delay_seconds: int = 0,
    commit: bool = False,
) -> Job:
    payload = {**(extra or {})}
    if version_id is not None:
        payload["version_id"] = version_id
    existing_q = db.query(Job).filter(Job.kind == kind, Job.status.in_(["queued", "running"]))
    if version_id is not None:
        existing_q = existing_q.filter(Job.payload_json.contains(f'"version_id": {version_id}'))
    existing = existing_q.first()
    if existing:
        return existing
    when = _now() + timedelta(seconds=delay_seconds) if delay_seconds else _now()
    job = Job(kind=kind, status="queued", payload_json=json.dumps(payload), next_run_at=when)
    db.add(job)
    db.flush()
    if commit:
        db.commit()
        db.refresh(job)
    return job


def enqueue_pipeline(db: Session, version_id: int, *, commit: bool = False) -> Job:
    version = db.query(DocumentVersion).filter(DocumentVersion.id == version_id).first()
    if version:
        version.processing_status = "queued"
        version.processing_error = None
    return enqueue(db, "extract", version_id, commit=commit)


def claim_one(db: Session) -> Job | None:
    now = _now()
    job = (
        db.query(Job)
        .filter(Job.status == "queued")
        .filter((Job.next_run_at.is_(None)) | (Job.next_run_at <= now))
        .order_by(Job.id.asc())
        .with_for_update()
        .first()
    )
    if not job:
        return None
    job.status = "running"
    job.attempts += 1
    job.started_at = now
    job.locked_by = "knowledge-worker"
    job.locked_at = now
    db.flush()
    return job


def succeed(db: Session, job: Job) -> None:
    job.status = "succeeded"
    job.finished_at = _now()
    job.error_text = None
    db.flush()


def fail(db: Session, job: Job, error: str) -> None:
    job.error_text = error[:4000]
    job.finished_at = _now()
    if job.attempts >= job.max_attempts:
        job.status = "dead"
        payload = json.loads(job.payload_json or "{}")
        version_id = payload.get("version_id")
        if version_id and job.kind != "embed":
            version = db.query(DocumentVersion).filter(DocumentVersion.id == version_id).first()
            if version:
                version.processing_status = "failed"
                version.processing_error = error[:2000]
    else:
        job.status = "queued"
        job.next_run_at = _now() + timedelta(seconds=min(60 * (2 ** (job.attempts - 1)), 600))
    db.flush()


def version_id_of(job: Job) -> int | None:
    try:
        return int(json.loads(job.payload_json or "{}").get("version_id"))
    except (TypeError, ValueError):
        return None


def content_hash(text: str | None) -> str | None:
    if not text:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
