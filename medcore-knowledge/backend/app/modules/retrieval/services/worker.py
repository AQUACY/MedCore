from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.modules.retrieval.services import jobs as jobsvc
from app.modules.retrieval.services.pipeline import embed_version, index_version
from app.shared.models.job import Job

log = logging.getLogger("medcore.knowledge.worker")


def process_one(db: Session | None = None) -> bool:
    own = db is None
    session = db or SessionLocal()
    try:
        job = jobsvc.claim_one(session)
        if not job:
            if own:
                session.rollback()
            return False
        version_id = jobsvc.version_id_of(job)
        try:
            if job.kind == "notify_reviews":
                from app.modules.compliance.services.notices import refresh_review_notices

                refresh_review_notices(session)
                jobsvc.enqueue(session, "notify_reviews", delay_seconds=6 * 3600)
            elif job.kind == "embed":
                if not version_id:
                    raise ValueError("Job payload is missing version_id")
                embed_version(session, version_id)
            elif job.kind in {"extract", "chunk", "index_keyword", "reindex"}:
                if not version_id:
                    raise ValueError("Job payload is missing version_id")
                index_version(session, version_id, commit=False)
            else:
                raise ValueError(f"Unknown job kind {job.kind}")
            jobsvc.succeed(session, job)
            session.commit()
        except Exception as exc:  # noqa: BLE001 — job failure must not kill the worker
            session.rollback()
            session2 = SessionLocal()
            try:
                fresh = session2.query(Job).filter_by(id=job.id).first()
                if fresh:
                    jobsvc.fail(session2, fresh, str(exc))
                    session2.commit()
            finally:
                session2.close()
            if "unavailable" in str(exc).lower():
                log.warning("Job %s waiting: %s", job.id, exc)
            else:
                log.exception("Job %s failed", job.id)
        return True
    finally:
        if own:
            session.close()


def drain(limit: int = 20) -> int:
    n = 0
    for _ in range(limit):
        if not process_one():
            break
        n += 1
    return n
