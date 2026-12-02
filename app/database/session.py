from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings


@lru_cache(maxsize=4)
def _session_factory_for_url(database_url: str) -> sessionmaker[Session]:
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 5}
    else:
        connect_args = {"connect_timeout": 5}
    engine: Engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_timeout=5,
    )
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session_factory() -> sessionmaker[Session]:
    database_url = Settings.DATABASE_URL
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured.")
    return _session_factory_for_url(database_url)
