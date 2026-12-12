import os
from alembic import context
from backend.database_config import database_url
from sqlalchemy import create_engine

engine = create_engine(database_url())
with engine.begin() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
