from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(db_path: str):
    return create_engine(f"sqlite:///{db_path}", future=True)


def make_session_factory(db_path: str):
    engine = make_engine(db_path)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
