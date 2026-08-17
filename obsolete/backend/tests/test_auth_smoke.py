"""Smoke test using SQLite — run: pytest -q"""

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "medcore_test.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-medcore-1234567890")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    from app.core.config import get_settings

    get_settings.cache_clear()

    import app.core.database as database
    import app.shared.models  # noqa: F401

    engine = create_engine(
        url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    database.Base.metadata.create_all(bind=engine)

    database.engine = engine
    database.SessionLocal = TestingSessionLocal

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    from app.shared.services.seed import seed_database

    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import get_db

    app.dependency_overrides[get_db] = override_get_db
    # Avoid lifespan re-seeding against MySQL URL
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_login_and_create_ticket(client):
    login = client.post("/api/v1/auth/login/json", json={"username": "staff1", "password": "Staff@12345"})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "staff1"

    cats = client.get("/api/v1/config/categories", headers=headers)
    pris = client.get("/api/v1/config/priorities", headers=headers)
    assert cats.status_code == 200 and pris.status_code == 200
    category_id = cats.json()[0]["id"]
    priority_id = next(p["id"] for p in pris.json() if p["code"] == "normal")

    created = client.post(
        "/api/v1/tickets",
        headers=headers,
        json={
            "title": "Pharmacy printer offline",
            "description": "The main pharmacy printer is not responding.",
            "category_id": category_id,
            "priority_id": priority_id,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["ticket_number"].startswith("MED-ICT-")
    assert body["status_code"] == "new"
