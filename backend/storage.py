from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, UniqueConstraint, JSON

metadata = MetaData()
runs = Table(
    "analysis_runs", metadata,
    Column("id", String(36), primary_key=True),
    Column("request_key", String(128), nullable=False, unique=True),
    Column("dataset_id", String(64), nullable=False),
    Column("interval", Integer, nullable=False),
    Column("report", JSON, nullable=False),
)
decisions = Table(
    "decisions", metadata,
    Column("run_id", ForeignKey("analysis_runs.id"), primary_key=True),
    Column("choice", String(10), nullable=False),
    Column("recorded_at", String(40), nullable=False),
)
