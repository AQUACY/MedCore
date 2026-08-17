import threading
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.governance.routers.documents import router as documents_router
from app.modules.governance.routers.lookups import router as lookups_router
from app.modules.workflow.routers.workflow import router as workflow_router
from app.modules.compliance.routers.reviews import router as reviews_router
from app.modules.compliance.routers.notices import router as notices_router
from app.modules.governance.routers.relations import router as relations_router
from app.modules.retrieval.routers.search import router as search_router
from app.modules.events.routers.events import router as events_router
from app.modules.retrieval.routers.ask import router as ask_router
from app.modules.connector.routers.connector import router as connector_router
from app.shared.routers.auth import router as auth_router
from app.shared.routers.auth import users_router
from app.shared.routers.organization import org_router
from app.shared.services.seed import seed_database
from app.worker import start_background, stop_background

import app.shared.models  # noqa: F401
import app.modules.governance.models  # noqa: F401
import app.modules.workflow.models.workflow  # noqa: F401
import app.modules.retrieval.models.chunk  # noqa: F401
import app.modules.compliance.models.compliance  # noqa: F401
import app.modules.analytics.models.analytics  # noqa: F401
import app.modules.events.models.event  # noqa: F401
import app.shared.models.setting  # noqa: F401

settings = get_settings()
_BACKEND_DIR = Path(__file__).resolve().parents[1]


def _run_migrations() -> None:
    from sqlalchemy import text
    from alembic.script import ScriptDirectory

    from app.core.database import engine

    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    heads = set(ScriptDirectory.from_config(cfg).get_heads())
    with engine.connect() as conn:
        try:
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        except Exception:
            current = None
    if current in heads:
        return
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    if settings.auto_migrate:
        _run_migrations()
    from app.core.ensure import ensure_schema

    ensure_schema()
    db = SessionLocal()
    try:
        seed_database(db)
        from app.modules.retrieval.services.pipeline import enqueue_missing_embeddings, reindex_missing
        from app.modules.retrieval.services.vectors import get_vector_index

        reindex_missing(db)
        get_vector_index().load(db)
        enqueue_missing_embeddings(db)
        from app.modules.compliance.services.notices import refresh_review_notices
        from app.modules.retrieval.services import jobs as jobsvc

        refresh_review_notices(db)
        jobsvc.enqueue(db, "notify_reviews", delay_seconds=6 * 3600, commit=True)
    finally:
        db.close()
    start_background()

    def _warm():
        try:
            from app.modules.retrieval.services import llm as llm_svc

            llm_svc.adopt_fast_default()
            if llm_svc.available():
                llm_svc.preload()
        except Exception:
            pass

    threading.Thread(target=_warm, name="knowledge-warm", daemon=True).start()
    yield
    stop_background()


app = FastAPI(
    title=settings.app_name,
    description="MedCore Knowledge — controlled hospital documents and institutional knowledge.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api = settings.api_v1_prefix
app.include_router(auth_router, prefix=api)
app.include_router(users_router, prefix=api)
app.include_router(org_router, prefix=api)
app.include_router(lookups_router, prefix=api)
app.include_router(documents_router, prefix=api)
app.include_router(workflow_router, prefix=api)
app.include_router(reviews_router, prefix=api)
app.include_router(notices_router, prefix=api)
app.include_router(relations_router, prefix=api)
app.include_router(search_router, prefix=api)
app.include_router(events_router, prefix=api)
app.include_router(ask_router, prefix=api)
app.include_router(connector_router, prefix=api)


@app.get("/health")
def health():
    from app.modules.retrieval.services.embed import model_available
    from app.modules.retrieval.services.ocr import available as ocr_available
    from app.modules.retrieval.services.vectors import get_vector_index

    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "semantic": get_vector_index().has_vectors() and model_available(),
        "ocr": ocr_available(),
    }


@app.get("/")
def root():
    return {
        "app": settings.app_name,
        "docs": "/docs",
        "health": "/health",
        "api": api,
    }
