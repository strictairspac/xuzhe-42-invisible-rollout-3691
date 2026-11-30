from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.database import engine
from src.encoding import new_id, now_ms
from src.models import measurements


def _identity(client: str, registration_fp: str, table_fp: str):
    return (
        measurements.c.client == client,
        measurements.c.registration_fingerprint == registration_fp,
        measurements.c.table_fingerprint == table_fp,
    )


def save(connection, client: str, registration_fp: str, shape: dict, qualifying: bool,
         evidence: dict, ticket: str, run_id: str) -> dict:
    """Record (or refresh) one client's evidence for a version and table shape.

    Identity is (client, registration fingerprint, table fingerprint), so
    re-running the same rehearsal overwrites its own row instead of duplicating
    it, and the evidence survives for reuse by later release tickets. A
    concurrent duplicate insert is absorbed and turns into an update.
    """
    identity = _identity(client, registration_fp, shape["fingerprint"])
    row = {
        "id": new_id(), "client": client, "registration_fingerprint": registration_fp,
        "table_fingerprint": shape["fingerprint"], "table_columns": shape["columns"],
        "default_access_code": shape["default"], "qualifying": qualifying,
        "evidence": evidence, "rollout_ticket": ticket, "run_id": run_id,
        "created_at_ms": now_ms(),
    }
    existing = connection.execute(select(measurements.c.id).where(*identity)).scalar_one_or_none()
    if existing is None:
        try:
            with connection.begin_nested():
                connection.execute(measurements.insert().values(**row))
            return row
        except IntegrityError:
            existing = connection.execute(
                select(measurements.c.id).where(*identity)
            ).scalar_one()
    row["id"] = existing
    connection.execute(measurements.update().where(measurements.c.id == existing).values(**row))
    return row


def find(connection, client: str, registration_fp: str, table_fp: str):
    return connection.execute(
        select(measurements).where(*_identity(client, registration_fp, table_fp))
    ).mappings().first()


def list_for_client(client: str):
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(
            select(measurements).where(measurements.c.client == client)
            .order_by(measurements.c.created_at_ms.desc())
        ).mappings()]
