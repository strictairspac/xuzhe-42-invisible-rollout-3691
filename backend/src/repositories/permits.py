from sqlalchemy import select

from src.constants import Action
from src.database import engine
from src.encoding import new_id, now_ms
from src.models import measurements, permits, registrations, TRIAL_TABLE_ID, trial_tables
from src.repositories.audit import record


class PermitDenied(Exception):
    """Raised when a permit cannot be issued; carries a machine-readable reason."""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


def _locked_registration(connection, client: str):
    """Read a client's registration under a row lock so it cannot change mid-check."""
    return connection.execute(
        select(registrations).where(registrations.c.client == client).with_for_update()
    ).mappings().first()


def _locked_trial_table(connection):
    return connection.execute(
        select(trial_tables).where(trial_tables.c.id == TRIAL_TABLE_ID).with_for_update()
    ).mappings().first()


def issue(client: str, ticket: str, actor: str) -> dict:
    """Issue an exposure permit for one client, or deny it.

    The decision is made inside a single transaction that holds row locks on
    the client's registration and on the current trial table. A permit is only
    granted when the registered version AND the current trial-table fingerprint
    both equal what the qualifying measurement was taken against. If either
    changed since the evidence was recorded, the request is denied and the
    client must retest.
    """
    with engine.begin() as connection:
        registration = _locked_registration(connection, client)
        if registration is None:
            raise PermitDenied("not_registered", f"{client} has no registered version")
        table = _locked_trial_table(connection)
        if table is None:
            raise PermitDenied("no_trial_table", "the trial table has not been provisioned")

        measurement = connection.execute(
            select(measurements).where(
                measurements.c.client == client,
                measurements.c.registration_fingerprint == registration["fingerprint"],
                measurements.c.table_fingerprint == table["fingerprint"],
            ).with_for_update()
        ).mappings().first()

        if measurement is None:
            # Distinguish "measured a different version" from "measured a
            # different table" so the operator knows exactly what to retest.
            same_version = connection.execute(
                select(measurements.c.id).where(
                    measurements.c.client == client,
                    measurements.c.registration_fingerprint == registration["fingerprint"],
                ).limit(1)
            ).first()
            any_evidence = connection.execute(
                select(measurements.c.id).where(measurements.c.client == client).limit(1)
            ).first()
            if any_evidence is None:
                raise PermitDenied("no_evidence", f"{client} has no measured evidence")
            if same_version is not None:
                raise PermitDenied(
                    "trial_table_changed",
                    f"the trial table changed since {client}'s evidence was recorded",
                )
            raise PermitDenied(
                "registration_changed",
                f"{client}'s registered version changed since its evidence was recorded",
            )

        if not measurement["qualifying"]:
            raise PermitDenied(
                "evidence_incompatible",
                f"{client}'s evidence does not clear every required stage",
            )

        row = {
            "id": new_id(), "client": client, "rollout_ticket": ticket,
            "registration_fingerprint": registration["fingerprint"],
            "table_fingerprint": table["fingerprint"],
            "table_columns": table["columns"], "default_access_code": table["default_access_code"],
            "measurement_id": measurement["id"], "issued_by": actor, "issued_at_ms": now_ms(),
        }
        connection.execute(permits.insert().values(**row))
        record(connection, actor, Action.PERMIT_ISSUED, row["id"])
        return row


def history(client: str | None = None, ticket: str | None = None):
    query = select(permits).order_by(permits.c.issued_at_ms.desc(), permits.c.id.desc())
    if client:
        query = query.where(permits.c.client == client)
    if ticket:
        query = query.where(permits.c.rollout_ticket == ticket)
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


def latest(client: str):
    with engine.connect() as connection:
        row = connection.execute(
            select(permits).where(permits.c.client == client)
            .order_by(permits.c.issued_at_ms.desc(), permits.c.id.desc()).limit(1)
        ).mappings().first()
        return dict(row) if row else None
