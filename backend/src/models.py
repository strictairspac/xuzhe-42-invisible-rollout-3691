from sqlalchemy import (
    JSON, BigInteger, Boolean, Column, ForeignKey, Index, Integer, MetaData, String, Table, Text,
    UniqueConstraint,
)


metadata = MetaData()
users = Table(
    "users", metadata,
    Column("email", String(160), primary_key=True),
    Column("role", String(16), nullable=False),
    Column("password_hash", String(256), nullable=False),
)
inputs = Table(
    "input_batches", metadata,
    Column("id", String(36), primary_key=True),
    Column("label", String(100), nullable=False),
    Column("owner", String(160), ForeignKey("users.email"), nullable=False),
    Column("checksum", String(64), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("is_demo", Boolean, nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
)
runs = Table(
    "runs", metadata,
    Column("id", String(36), primary_key=True),
    Column("input_id", String(36), ForeignKey("input_batches.id"), nullable=False),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    Column("finished_at_ms", BigInteger),
    Column("attempts", Integer, nullable=False),
    Column("claim", String(36)),
    Column("lease_at_ms", BigInteger),
    Column("error", Text),
    Index("runs_claim_order", "status", "created_at_ms"),
)
results = Table(
    "run_evidence", metadata,
    Column("run_id", String(36), ForeignKey("runs.id"), primary_key=True),
    Column("checksum", String(64), nullable=False),
    Column("evidence", JSON, nullable=False),
)
audits = Table(
    "audit_events", metadata,
    Column("id", String(36), primary_key=True),
    Column("actor", String(160), ForeignKey("users.email"), nullable=False),
    Column("action", String(24), nullable=False),
    Column("subject", String(36), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    Index("audit_created", "created_at_ms"),
)

# The single current trial-table shape: ordered columns and access-code
# default. Its fingerprint is what every stored measurement is compared
# against, so changing either field makes every client's evidence stale.
TRIAL_TABLE_ID = "current"
trial_tables = Table(
    "trial_tables", metadata,
    Column("id", String(16), primary_key=True),
    Column("columns", JSON, nullable=False),
    Column("default_access_code", String(36), nullable=False),
    Column("fingerprint", String(64), nullable=False),
    Column("version", Integer, nullable=False),
    Column("updated_by", String(160), ForeignKey("users.email"), nullable=True),
    Column("updated_at_ms", BigInteger, nullable=False),
)

# The version currently on register for each printing client. Registering a new
# version replaces this row. The fingerprint changes only when that client's
# own contracts change, so other clients keep their measured evidence.
registrations = Table(
    "registrations", metadata,
    Column("client", String(36), primary_key=True),
    Column("fingerprint", String(64), nullable=False),
    Column("contracts", JSON, nullable=False),
    Column("rollout_ticket", String(36), nullable=False),
    Column("registered_by", String(160), ForeignKey("users.email"), nullable=False),
    Column("registered_at_ms", BigInteger, nullable=False),
)

# Measured evidence, reusable across release tickets. Its identity is the
# client's registered version plus the trial-table shape it was measured
# against; the release ticket is deliberately absent from the key so a later
# ticket can reuse it.
measurements = Table(
    "measurements", metadata,
    Column("id", String(36), primary_key=True),
    Column("client", String(36), nullable=False),
    Column("registration_fingerprint", String(64), nullable=False),
    Column("table_fingerprint", String(64), nullable=False),
    Column("table_columns", JSON, nullable=False),
    Column("default_access_code", String(36), nullable=False),
    Column("qualifying", Boolean, nullable=False),
    Column("evidence", JSON, nullable=False),
    Column("rollout_ticket", String(36), nullable=False),
    Column("run_id", String(36), ForeignKey("runs.id"), nullable=False),
    Column("created_at_ms", BigInteger, nullable=False),
    UniqueConstraint("client", "registration_fingerprint", "table_fingerprint", name="measurement_identity"),
    Index("measurement_lookup", "client", "registration_fingerprint", "table_fingerprint"),
)

# Issued exposure permits. Append-only: each row snapshots the registered
# version and trial-table fingerprint verified at issuance, so later
# registrations or table changes never rewrite history. Historical permits are
# for read-back only.
permits = Table(
    "permits", metadata,
    Column("id", String(36), primary_key=True),
    Column("client", String(36), nullable=False),
    Column("rollout_ticket", String(36), nullable=False),
    Column("registration_fingerprint", String(64), nullable=False),
    Column("table_fingerprint", String(64), nullable=False),
    Column("table_columns", JSON, nullable=False),
    Column("default_access_code", String(36), nullable=False),
    Column("measurement_id", String(36), ForeignKey("measurements.id"), nullable=False),
    Column("issued_by", String(160), ForeignKey("users.email"), nullable=False),
    Column("issued_at_ms", BigInteger, nullable=False),
    Index("permit_history", "issued_at_ms"),
    Index("permit_ticket", "rollout_ticket", "issued_at_ms"),
)
