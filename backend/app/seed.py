"""Optional Python idempotent database seeder.

Loads sql/seed.sql statements into MySQL 8.0 and optionally updates password hashes
using pwdlib[argon2] if installed.

Usage (from backend/):
    py -m app.seed
"""

from pathlib import Path

from sqlalchemy import text

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.users import User

SEED_SQL_PATH = Path(__file__).resolve().parents[2] / "sql" / "seed.sql"

DEMO_PASSWORDS = {
    "ADM-01": "Demo@2026",
    "MGR-01": "Demo@2026",
    "MGR-02": "Demo@2026",
    "MGR-03": "Demo@2026",
    "DP-101": "Partner@2026",
    "DP-102": "Partner@2026",
    "DP-103": "Partner@2026",
    "DP-104": "Partner@2026",
}


def run_seed() -> None:
    if not SEED_SQL_PATH.exists():
        raise FileNotFoundError(f"Seed SQL file not found at {SEED_SQL_PATH}")

    raw_sql = SEED_SQL_PATH.read_text(encoding="utf-8")
    # Strip line comments and split statements safely
    lines = [ln for ln in raw_sql.splitlines() if not ln.strip().startswith("--")]
    statements = [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]

    db = SessionLocal()
    try:
        for stmt in statements:
            if stmt.upper().startswith("USE "):
                continue
            db.execute(text(stmt))
        db.commit()

        # Refresh demo user Argon2id hashes via pwdlib when available
        for user_id, plain in DEMO_PASSWORDS.items():
            user = db.get(User, user_id)
            if user and not user.password_hash:
                user.password_hash = hash_password(plain)
        db.commit()
        print("FreshKart seed data loaded idempotently.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
