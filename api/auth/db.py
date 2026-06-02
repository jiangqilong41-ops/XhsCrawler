from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

from sqlalchemy import Column, DateTime, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from database.models import User

from .password import hash_password
from .settings import get_auth_settings


Base = declarative_base()


class TokenBlacklist(Base):
    __tablename__ = "webui_token_blacklist"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    token = Column(String, unique=True, index=True, nullable=False)
    token_type = Column(String, nullable=False)
    revoked_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)
    user_id = Column(Integer, nullable=False)


_ENGINE = None
_ENGINE_PATH: Path | None = None
_SESSION_FACTORY = None


def _ensure_session_factory():
    global _ENGINE
    global _ENGINE_PATH
    global _SESSION_FACTORY

    settings = get_auth_settings()
    db_path = settings.auth_db_path.resolve()
    if _SESSION_FACTORY is not None and _ENGINE_PATH == db_path:
        return _SESSION_FACTORY

    if _ENGINE is not None:
        _ENGINE.dispose()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    _ENGINE = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    _ENGINE_PATH = db_path
    _SESSION_FACTORY = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=_ENGINE,
        expire_on_commit=False,
    )
    return _SESSION_FACTORY


def get_engine():
    _ensure_session_factory()
    return _ENGINE


def open_session() -> Session:
    return _ensure_session_factory()()


def get_db() -> Generator[Session, None, None]:
    db = open_session()
    try:
        yield db
    finally:
        db.close()


def reset_auth_db_cache() -> None:
    global _ENGINE
    global _ENGINE_PATH
    global _SESSION_FACTORY

    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _ENGINE_PATH = None
    _SESSION_FACTORY = None


def _seed_admin_user(db: Session) -> None:
    settings = get_auth_settings()
    if not settings.admin_bootstrap_ready:
        raise RuntimeError(
            "sqlite_tables.db 的 user 表为空，请设置 WEBUI_ADMIN_USERNAME 和 WEBUI_ADMIN_PASSWORD 后再启动 WebUI。"
        )

    admin_name = settings.admin_name or settings.admin_username
    now = datetime.now(timezone.utc)
    db.add(
        User(
            username=settings.admin_username,
            password=hash_password(settings.admin_password or ""),
            name=admin_name,
            permission="管理员",
            team="默认团队",
            region=["all"],
            last_login_at=now,
            last_used_at=now,
            password_updated_at=now,
        )
    )
    db.commit()


def init_auth_database() -> None:
    engine = get_engine()
    User.__table__.create(bind=engine, checkfirst=True)
    TokenBlacklist.__table__.create(bind=engine, checkfirst=True)

    with open_session() as db:
        has_users = db.query(User.id).first() is not None
        if not has_users:
            _seed_admin_user(db)
