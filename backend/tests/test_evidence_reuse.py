"""Integration tests for evidence reuse and permit issuance.

They run only when ``TEST_DATABASE_URL`` points at a MySQL 8 / MariaDB
database, because the rehearsal relies on real INVISIBLE-column behaviour.
"""

import copy
import os

import pytest

DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")

pytest.importorskip("pymysql")
from sqlalchemy import create_engine  # noqa: E402

import src.database as database  # noqa: E402
from src.constants import Role  # noqa: E402
from src.domain.engine import compute  # noqa: E402
from src.domain.fixtures import SAMPLE  # noqa: E402
from src.domain.inputs import Payload  # noqa: E402
from src.models import metadata, runs, users  # noqa: E402
from src.repositories.batches import create_batch  # noqa: E402
from src.repositories.permits import PermitDenied, history, issue  # noqa: E402
from src.repositories.registrations import upsert as register  # noqa: E402
from src.repositories.runs import enqueue, finish  # noqa: E402
from src.repositories.trial_table import read as read_table, update as update_table  # noqa: E402
from src.security.passwords import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def database():
    engine = create_engine(DATABASE_URL, pool_size=5)
    database.engine = engine
    metadata.drop_all(engine)
    metadata.create_all(engine)
    with engine.begin() as connection:
        for role in Role:
            connection.execute(users.insert().values(
                email=f"{role}@demo.local", role=role, password_hash=hash_password("pw"),
            ))
    yield engine
    metadata.drop_all(engine)
    engine.dispose()


def _measure(data: dict) -> None:
    """Write a batch, run the rehearsal, and persist evidence as the worker does."""
    payload = Payload.model_validate(data)
    batch = create_batch("t", payload.model_dump(mode="json"), "operator@demo.local")
    run = enqueue(batch["id"], "operator@demo.local")
    table = read_table()
    evidence = compute(payload, database.engine, table["columns"], table["default_access_code"])
    with database.engine.begin() as connection:
        connection.execute(runs.update().where(runs.c.id == run["id"]).values(
            status="running", claim="c", attempts=1,
        ))
    finish(run["id"], "c", "operator@demo.local", evidence=evidence)


def _issue(client: str, ticket: str = "TICKET") -> str:
    try:
        issue(client, ticket, "operator@demo.local")
        return "issued"
    except PermitDenied as denial:
        return denial.reason


def test_evidence_reused_across_release_tickets():
    _measure(SAMPLE)
    assert _issue("PRINT-PANEL", "TICKET-1") == "issued"
    # A new ticket, unchanged contracts and table, reuses the same evidence.
    changed = copy.deepcopy(SAMPLE)
    changed["rollout_ticket"] = "TICKET-2"
    _measure(changed)
    assert _issue("PRINT-PANEL", "TICKET-2") == "issued"
    assert len({row["rollout_ticket"] for row in history(client="PRINT-PANEL")}) == 2


def test_contract_change_invalidates_only_that_client():
    _measure(SAMPLE)
    assert _issue("PRINT-PANEL") == "issued"
    assert _issue("WAYFINDING") == "issued"

    changed = copy.deepcopy(SAMPLE)
    # Change a single contract field of PRINT-PANEL without re-measuring.
    changed["consumers"][0]["current"]["write_style"] = "named"
    with database.engine.begin() as connection:
        register(connection, changed["consumers"][0], "TICKET-2", "operator@demo.local")

    assert _issue("PRINT-PANEL") == "registration_changed"
    assert _issue("WAYFINDING") == "issued"


def test_table_change_invalidates_every_client_until_retest():
    _measure(SAMPLE)
    assert _issue("PRINT-PANEL") == "issued"

    update_table(["door_id", "label_text", "access_code"], "OTHER", "admin@demo.local")
    assert _issue("PRINT-PANEL") == "trial_table_changed"
    assert _issue("WAYFINDING") == "trial_table_changed"

    # Retesting against the new table restores eligibility.
    changed = copy.deepcopy(SAMPLE)
    changed["default_access_code"] = "OTHER"
    _measure(changed)
    assert _issue("PRINT-PANEL") == "issued"


def test_unchanged_table_update_is_a_noop():
    before = read_table()
    after = update_table(list(before["columns"]), before["default_access_code"], "admin@demo.local")
    assert after["version"] == before["version"]
    assert after["fingerprint"] == before["fingerprint"]


def test_permit_snapshots_fingerprints_and_is_read_only():
    _measure(SAMPLE)
    permit = issue("PRINT-PANEL", "TICKET-1", "operator@demo.local")
    table = read_table()
    assert permit["table_fingerprint"] == table["fingerprint"]
    # A later table change must not rewrite the issued permit.
    update_table(["door_id", "label_text", "access_code"], "OTHER", "admin@demo.local")
    stored = history(client="PRINT-PANEL")[0]
    assert stored["id"] == permit["id"]
    assert stored["table_fingerprint"] == permit["table_fingerprint"]


def test_unregistered_client_has_no_evidence():
    assert _issue("UNKNOWN") == "not_registered"
