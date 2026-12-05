import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

_env = Path(__file__).resolve().parents[1] / ".env"  # local secrets file, never committed
if _env.exists() and "DATABASE_URL" not in os.environ:
    for line in _env.read_text().splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "DATABASE_URL":
            os.environ["DATABASE_URL"] = v.strip().strip('"')

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://medbuddy:medbuddy@localhost:5433/interactions")
if DATABASE_URL.startswith("postgresql://"):  # the form Supabase hands out
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix("postgresql://")

# Serverless (Vercel) opens a connection per request through Supabase's pooler, which cannot keep prepared
# statements: no client pool, no server-side prepares.
engine = create_engine(DATABASE_URL, connect_args={"prepare_threshold": None},
                       **({"poolclass": NullPool} if os.environ.get("VERCEL") else {}))
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db
