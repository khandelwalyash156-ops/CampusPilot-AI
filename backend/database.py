import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

# Resolve the project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Default to local SQLite for development; use DATABASE_URL in production (e.g., PostgreSQL)
DATABASE_PATH = BASE_DIR / "campuspilot.db"
_raw_database_url = os.getenv("DATABASE_URL", "").strip()

if _raw_database_url:
    if _raw_database_url.startswith("postgres://"):
        _raw_database_url = _raw_database_url.replace("postgres://", "postgresql://", 1)
    DATABASE_URL = _raw_database_url
else:
    DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_kwargs = {}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **engine_kwargs)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()
