from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None


def upgrade():
    op.create_table("analysis_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("request_key", sa.String(128), nullable=False, unique=True),
        sa.Column("dataset_id", sa.String(64), nullable=False),
        sa.Column("interval", sa.Integer, nullable=False),
        sa.Column("report", sa.JSON, nullable=False))
    op.create_table("decisions",
        sa.Column("run_id", sa.String(36), sa.ForeignKey("analysis_runs.id"), primary_key=True),
        sa.Column("choice", sa.String(10), nullable=False),
        sa.Column("recorded_at", sa.String(40), nullable=False))
