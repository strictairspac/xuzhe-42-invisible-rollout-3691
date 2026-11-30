from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.database import engine
from src.domain.versions import registration_fingerprint
from src.encoding import now_ms
from src.models import registrations


def upsert(connection, consumer: dict, ticket: str, actor: str) -> dict:
    """Register (or re-register) one client's current version.

    The fingerprint is derived from the contract pair, so re-registering an
    unchanged version keeps earlier measurements valid, while any contract
    change yields a new fingerprint and therefore requires fresh evidence.
    The row is locked so a concurrent issuance serialises against it.
    """
    fingerprint = registration_fingerprint(consumer)
    client = consumer["current"]["name"]
    row = {
        "client": client, "fingerprint": fingerprint, "contracts": consumer,
        "rollout_ticket": ticket, "registered_by": actor, "registered_at_ms": now_ms(),
    }
    existing = connection.execute(
        select(registrations).where(registrations.c.client == client).with_for_update()
    ).mappings().first()
    if existing is None:
        try:
            with connection.begin_nested():
                connection.execute(registrations.insert().values(**row))
            return row
        except IntegrityError:
            # Another transaction inserted this client first; fall through to
            # the update path and re-read its committed fingerprint.
            existing = connection.execute(
                select(registrations).where(registrations.c.client == client).with_for_update()
            ).mappings().first()
    if existing is not None and existing["fingerprint"] != fingerprint:
        connection.execute(
            registrations.update().where(registrations.c.client == client).values(**row)
        )
    return row


def register_payload(connection, payload, ticket: str, actor: str) -> list[dict]:
    return [
        upsert(connection, consumer.model_dump(mode="json"), ticket, actor)
        for consumer in payload.consumers
    ]


def list_registrations():
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(
            select(registrations).order_by(registrations.c.client)
        ).mappings()]


def get(client: str):
    with engine.connect() as connection:
        row = connection.execute(
            select(registrations).where(registrations.c.client == client)
        ).mappings().first()
        return dict(row) if row else None
