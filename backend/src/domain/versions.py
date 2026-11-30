from hashlib import sha256

from ..encoding import canonical
from .inputs import Consumer


def digest(value) -> str:
    return sha256(canonical(value).encode()).hexdigest()


def registration_fingerprint(consumer) -> str:
    """Identity of one printing client's registered version.

    The registered current/proposed pair is the identity, so evidence measured
    for one version stops matching as soon as any contract field of this client
    changes. Other clients' fingerprints are untouched, and the release ticket
    is deliberately absent so evidence can be reused by later tickets.
    """
    if not isinstance(consumer, Consumer):
        consumer = Consumer.model_validate(consumer)
    return digest(consumer.model_dump(mode="json"))


def table_fingerprint(columns, default: str) -> str:
    """Identity of the trial table: ordered columns plus access-code default.

    Order matters because wildcard reads and positional writes observe it; the
    default matters because omitted access codes are filled with it. A change
    to either makes every client's evidence stale.
    """
    return digest({"columns": list(columns), "default": default})


def table_shape(columns, default: str) -> dict:
    """An exact trial-table shape, with its fingerprint."""
    ordered = list(columns)
    return {"columns": ordered, "default": default, "fingerprint": table_fingerprint(ordered, default)}
