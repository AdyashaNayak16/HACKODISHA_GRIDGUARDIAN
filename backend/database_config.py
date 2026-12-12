import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url


def database_url():
    value = os.getenv("DATABASE_URL")
    if not value:
        env_file = Path(__file__).resolve().parents[1] / ".env.local"
        value = dotenv_values(env_file).get("DATABASE_URL")
    url = make_url(value or "sqlite:///gridguardian.db")
    if url.drivername == "postgresql":
        return url.set(drivername="postgresql+psycopg")
    return url
