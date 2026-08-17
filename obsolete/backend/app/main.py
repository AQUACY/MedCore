from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.shared.routers.auth import router as auth_router
from app.shared.routers.auth import users_router
from app.shared.routers.organization import audit_router, notify_router, org_router
from app.modules.support.routers.tickets import config_router, tickets_router
from app.modules.support.routers.dashboards import dash_router, reports_router
from app.modules.support.routers.public import public_router
from app.modules.ai.routers.ai import ai_router
from app.shared.services.seed import seed_database
from app.core.schema_patch import ensure_schema

# Ensure all models are registered
import app.shared.models  # noqa: F401
import app.modules.support.models.ticket  # noqa: F401
import app.modules.ai.models.ai  # noqa: F401

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="MedCore API",
    description="MedCore Hospital Staff Support Platform — Phase 1 Support/Ticketing",
    version="1.0.0",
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
app.include_router(notify_router, prefix=api)
app.include_router(audit_router, prefix=api)
app.include_router(config_router, prefix=api)
app.include_router(tickets_router, prefix=api)
app.include_router(public_router, prefix=api)
app.include_router(ai_router, prefix=api)
app.include_router(dash_router, prefix=api)
app.include_router(reports_router, prefix=api)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


@app.get("/")
def root():
    return {
        "app": settings.app_name,
        "message": "MedCore API is running. Open the frontend at http://localhost:9000 (not this port).",
        "docs": "/docs",
        "health": "/health",
    }
