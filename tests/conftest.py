import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://medbuddy:medbuddy@localhost:5433/interactions_test")

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from medbuddy_interactions.db import SessionLocal, engine  # noqa: E402
from medbuddy_interactions.models import Base  # noqa: E402
from medbuddy_interactions.seed import seed  # noqa: E402

assert "test" in str(engine.url.database), "tests must never run against a real database"


@pytest.fixture(scope="session", autouse=True)
def database():
    with engine.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)


@pytest.fixture(autouse=True)
def clean():
    yield
    with engine.begin() as c:
        c.execute(text("DELETE FROM product WHERE verification_status = 'UNVERIFIED'"))


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s
