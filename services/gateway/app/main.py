import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.models import conversation  # noqa: F401
from app.models import identity  # noqa: F401
from app.routers import auth, chat, conversations, registry
from app.services import ollama_client
from app.services import runtime_config
from app.services.seed import seed_gateway


def _ensure_conversation_columns() -> None:
    try:
        with engine.begin() as conn:
            cols = {row[0] for row in conn.execute(text("SHOW COLUMNS FROM conversations"))}
            if "workspace_json" not in cols:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN workspace_json TEXT NULL"))
            if "parent_conversation_id" not in cols:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN parent_conversation_id VARCHAR(36) NULL"))
    except Exception:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_conversation_columns()
    db = SessionLocal()
    try:
        seed_gateway(db)
        runtime_config.load(db)
    finally:
        db.close()
    if get_settings().ollama_preload_on_startup:
        asyncio.create_task(ollama_client.preload())
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(registry.router)
app.include_router(chat.router)
app.include_router(conversations.router)


@app.get("/health")
def health():
    return {"ok": True, "service": "medcore-ai-gateway"}
