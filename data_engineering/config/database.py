"""Database connection helpers for MongoDB (operational) and PostgreSQL/SQLite (analytics)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from data_engineering.config.settings import Settings, get_settings


def get_mongodb_client(settings: Settings | None = None) -> Any:
    """Return a PyMongo client when MongoDB is enabled."""
    cfg = settings or get_settings()
    if not cfg.mongodb_enabled:
        return None
    from pymongo import MongoClient

    return MongoClient(cfg.mongodb_uri, serverSelectionTimeoutMS=5000)


def get_analytics_engine(settings: Settings | None = None, url: str | None = None) -> Engine:
    """Return a SQLAlchemy engine for PostgreSQL or SQLite analytics."""
    cfg = settings or get_settings()
    target_url = url or cfg.postgres_url
    connect_args: dict[str, Any] = {}
    if target_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(target_url, future=True, connect_args=connect_args)


def get_analytics_session_factory(engine: Engine) -> sessionmaker:
    """Return a configured SQLAlchemy sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
