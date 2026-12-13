from sqlalchemy import Column, Float, ForeignKey, Integer, String, Table, UniqueConstraint
from backend.storage import metadata

users = Table("gg_users", metadata,
    Column("id", String(36), primary_key=True),
    Column("username", String(64), unique=True, nullable=False),
    Column("recovery_digest", String(64), nullable=False),
    Column("password_hash", String(256), nullable=False))
sessions = Table("gg_sessions", metadata,
    Column("digest", String(64), primary_key=True),
    Column("user_id", ForeignKey("gg_users.id"), nullable=False),
    Column("expires", Integer, nullable=False, index=True))
buildings = Table("gg_buildings", metadata,
    Column("id", String(36), primary_key=True),
    Column("owner", ForeignKey("gg_users.id"), index=True, nullable=False),
    Column("name", String(100), nullable=False),
    Column("timezone", String(80), nullable=False),
    Column("count", Integer, nullable=False),
    UniqueConstraint("owner", "name"))
points = Table("gg_readings", metadata,
    Column("building", ForeignKey("gg_buildings.id"), primary_key=True),
    Column("interval", Integer, primary_key=True),
    Column("timestamp", String(32), nullable=False),
    Column("kw", Float, nullable=False))
account_runs = Table("gg_account_runs", metadata,
    Column("run_id", ForeignKey("analysis_runs.id"), primary_key=True),
    Column("owner", ForeignKey("gg_users.id"), nullable=False),
    Column("client_key", String(128), nullable=False),
    Column("created", Integer, nullable=False),
    UniqueConstraint("owner", "client_key"))
