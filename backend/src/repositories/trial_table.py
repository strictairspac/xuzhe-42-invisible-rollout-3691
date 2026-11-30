from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.database import engine
from src.domain.inputs import COLUMN_ORDER
from src.domain.versions import table_fingerprint
from src.encoding import now_ms
from src.models import TRIAL_TABLE_ID, trial_tables


DEFAULT_COLUMNS = list(COLUMN_ORDER)
DEFAULT_ACCESS_CODE = "PENDING"


def _new_row(columns, default: str, version: int, actor: str | None) -> dict:
    return {
        "id": TRIAL_TABLE_ID, "columns": list(columns), "default_access_code": default,
        "fingerprint": table_fingerprint(columns, default), "version": version,
        "updated_by": actor, "updated_at_ms": now_ms(),
    }


def _get(connection, lock: bool = False):
    query = select(trial_tables).where(trial_tables.c.id == TRIAL_TABLE_ID)
    if lock:
        query = query.with_for_update()
    return connection.execute(query).mappings().first()


def ensure(connection) -> dict:
    """Return the current trial-table row, installing the default if absent."""
    row = _get(connection)
    if row is not None:
        return dict(row)
    row = _new_row(DEFAULT_COLUMNS, DEFAULT_ACCESS_CODE, version=1, actor=None)
    try:
        with connection.begin_nested():
            connection.execute(trial_tables.insert().values(**row))
    except IntegrityError:
        # A concurrent caller provisioned it first; use that committed row.
        return dict(_get(connection))
    return row


def read() -> dict:
    with engine.begin() as connection:
        return ensure(connection)


def update(columns, default: str, actor: str) -> dict:
    """Install a new trial-table shape, bumping version and fingerprint on change.

    Unchanged input is a no-op, so an idempotent redeploy does not invalidate
    every client's evidence. The row is locked so an update serialises against
    in-flight permit issuance, which also locks it.
    """
    with engine.begin() as connection:
        ensure(connection)
        stored = dict(_get(connection, lock=True))
        fingerprint = table_fingerprint(columns, default)
        if stored["fingerprint"] == fingerprint:
            return stored
        row = _new_row(columns, default, version=stored["version"] + 1, actor=actor)
        connection.execute(
            trial_tables.update().where(trial_tables.c.id == TRIAL_TABLE_ID).values(
                columns=row["columns"], default_access_code=row["default_access_code"],
                fingerprint=row["fingerprint"], version=row["version"],
                updated_by=row["updated_by"], updated_at_ms=row["updated_at_ms"],
            )
        )
        return row

