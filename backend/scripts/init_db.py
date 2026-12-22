"""Bring the database schema up to date. Run from backend/: python -m scripts.init_db

The schema is owned by Alembic (migrations/versions). This script:
- on an empty database, or one already managed by Alembic, runs `alembic upgrade head`;
- on a database created by the older create_all-based version of this script (tables exist but there is
  no alembic_version table), applies the old catch-up ALTERs once and then stamps it at the current
  head, so later migrations apply normally.
"""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app import models  # noqa: F401
from app.core.database import Base, engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

NEW_PROFILE_COLUMNS = [
    ("course", "VARCHAR(128)"),
    ("batch", "VARCHAR(32)"),
    ("cgpa", "DOUBLE PRECISION"),
    ("tenth_percentage", "DOUBLE PRECISION"),
    ("twelfth_percentage", "DOUBLE PRECISION"),
    ("has_atkt", "BOOLEAN"),
    ("atkt_count", "INTEGER"),
    ("current_semester", "INTEGER"),
    ("gender", "VARCHAR(32)"),
    ("date_of_birth", "DATE"),
    ("personal_email", "VARCHAR(255)"),
    ("city", "VARCHAR(128)"),
    ("linkedin_url", "VARCHAR(512)"),
    ("github_url", "VARCHAR(512)"),
]


async def _table_exists(name: str) -> bool:
    async with engine.connect() as conn:
        found = await conn.scalar(text("SELECT to_regclass(:name) IS NOT NULL"), {"name": f"public.{name}"})
    await engine.dispose()
    return bool(found)


async def upgrade_legacy_schema() -> None:
    """Pre-Alembic path: create missing tables and add columns introduced after the first deploy."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all never alters existing tables, so add newer profile columns here.
        for column, sql_type in NEW_PROFILE_COLUMNS:
            await conn.execute(text(f"ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS {column} {sql_type}"))
        await conn.execute(text("ALTER TABLE users ALTER COLUMN hashed_password DROP NOT NULL"))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub VARCHAR(64)"))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(512)"))
        await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub)"))
        await conn.execute(text("ALTER TABLE registration_forms ADD COLUMN IF NOT EXISTS eligibility_json TEXT"))
        await conn.execute(text("ALTER TABLE companies ADD COLUMN IF NOT EXISTS hr_contact VARCHAR(255)"))
        await conn.execute(text("ALTER TABLE registrations ADD COLUMN IF NOT EXISTS status VARCHAR(32) DEFAULT 'APPLIED'"))
        await conn.execute(text("ALTER TABLE registrations ADD COLUMN IF NOT EXISTS review_note TEXT"))
        await conn.execute(text("ALTER TABLE registrations ADD COLUMN IF NOT EXISTS interview_at TIMESTAMPTZ"))
        await conn.execute(text("ALTER TABLE registrations ADD COLUMN IF NOT EXISTS interview_details TEXT"))
    await engine.dispose()


def main() -> None:
    config = Config(str(ALEMBIC_INI))
    legacy = asyncio.run(_table_exists("users")) and not asyncio.run(_table_exists("alembic_version"))
    if legacy:
        asyncio.run(upgrade_legacy_schema())
        command.stamp(config, "head")
        print("Existing database brought up to date and stamped with the current Alembic revision.")
    else:
        command.upgrade(config, "head")
        print("Database schema is at the latest Alembic revision.")


if __name__ == "__main__":
    main()
