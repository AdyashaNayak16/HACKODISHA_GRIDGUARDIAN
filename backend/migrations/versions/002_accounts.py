"""Add account-owned data without modifying legacy reports."""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"


def upgrade():
    op.create_table("gg_users", sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("recovery_digest", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False))
    op.create_table("gg_sessions", sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("gg_users.id"), nullable=False),
        sa.Column("expires", sa.Integer, nullable=False))
    op.create_index("ix_gg_sessions_expires", "gg_sessions", ["expires"])
    op.create_table("gg_buildings", sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("gg_users.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False), sa.Column("timezone", sa.String(80), nullable=False),
        sa.Column("count", sa.Integer, nullable=False), sa.UniqueConstraint("owner", "name"))
    op.create_index("ix_gg_buildings_owner","gg_buildings",["owner"])
    op.create_table("gg_readings",
        sa.Column("building", sa.String(36), sa.ForeignKey("gg_buildings.id"), primary_key=True),
        sa.Column("interval", sa.Integer, primary_key=True),
        sa.Column("timestamp", sa.String(32), nullable=False), sa.Column("kw", sa.Float, nullable=False))
    op.create_table("gg_account_runs",
        sa.Column("run_id", sa.String(36), sa.ForeignKey("analysis_runs.id"), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("gg_users.id"), nullable=False),
        sa.Column("client_key", sa.String(128), nullable=False), sa.Column("created", sa.Integer, nullable=False),
        sa.UniqueConstraint("owner","client_key"))
