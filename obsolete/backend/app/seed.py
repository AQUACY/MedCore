"""Manually seed (or re-seed) the database.

Usage (from backend/):
  python -m app.seed
"""

from app.core.database import Base, SessionLocal, engine
import app.shared.models  # noqa: F401
from app.shared.services.seed import seed_database


def main() -> None:
    print("Creating tables if missing...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        print("Seeding MedCore data...")
        seed_database(db)
        print("Done.")
        print()
        print("Pilot logins:")
        print("  admin  / Admin@12345")
        print("  staff1 / Staff@12345")
        print("  tech1  / Tech@12345")
        print("  lead1  / Lead@12345")
    finally:
        db.close()


if __name__ == "__main__":
    main()
