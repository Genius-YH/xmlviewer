from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    """테스트용 겸리 SQLite 엔진으로 database 모듈을 교체."""
    from app import database as dbmod

    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", factory)

    session = factory()
    yield SimpleNamespace(engine=engine, factory=factory, session=session)
    session.close()
