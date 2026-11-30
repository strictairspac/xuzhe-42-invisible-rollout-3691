from sqlalchemy import Engine

from .contract import predict
from .inputs import Consumer, Payload
from .mysql_probe import exercise
from .mysql_table import DROP, load, set_visibility
from .versions import registration_fingerprint

# Stage name, access_code visibility, and whether the client's proposed
# contract is under test. Order is the execution order.
STAGES = (
    ("hidden_current", False, False),
    ("visible_current", True, False),
    ("hidden_upgraded", False, True),
    ("visible_upgraded", True, True),
    ("hidden_rollback", False, True),
)

# Stages a client must pass before it can be cleared for exposure. An
# upgrading client must read and write both hidden and visible on its upgraded
# contract, and must still work hidden on its live contract and after rollback.
# A client that never upgrades must read and write both hidden and visible on
# its only contract.
UPGRADE_PATHS = ("hidden_current", "hidden_upgraded", "visible_upgraded", "hidden_rollback")
STABLE_PATHS = ("hidden_current", "visible_current")

_EVIDENCE_FIELDS = ("contract", "columns", "read_matches", "write_status", "compatible")


def required_paths(consumer: Consumer) -> tuple[str, ...]:
    return UPGRADE_PATHS if consumer.proposed else STABLE_PATHS


def run_stages(payload: Payload, db: Engine, shape: dict) -> list[dict]:
    columns = shape["columns"]
    default = shape["default"]
    with db.connect() as connection:
        try:
            load(connection, payload.representative, columns, default)
            stages = []
            for stage, visible, proposed in STAGES:
                set_visibility(connection, visible, default)
                rows = []
                for consumer in payload.consumers:
                    client = consumer.proposed if proposed and consumer.proposed else consumer.current
                    actual = exercise(connection, client, payload.representative, default)
                    if actual != predict(client, visible, columns):
                        raise ValueError(f"Python and MySQL disagree on {stage} contract {client.name}")
                    rows.append({
                        "consumer": client.name,
                        "contract": "proposed" if client is consumer.proposed else "current",
                        **actual,
                    })
                stages.append({
                    "stage": stage,
                    "blockers": [row["consumer"] for row in rows if not row["compatible"]],
                    "contracts": rows,
                })
            return stages
        finally:
            connection.execute(DROP)


def client_measurements(payload: Payload, stages: list[dict]) -> list[dict]:
    """Per-client measured evidence, ready to persist and reuse by later tickets."""
    measurements = []
    for consumer in payload.consumers:
        rows = {}
        for stage in stages:
            for contract in stage["contracts"]:
                if contract["consumer"] == consumer.current.name:
                    rows[stage["stage"]] = contract
        required = required_paths(consumer)
        qualifying = all(rows.get(path, {}).get("compatible") for path in required)
        measurements.append({
            "client": consumer.current.name,
            "registration_fingerprint": registration_fingerprint(consumer),
            "qualifying": qualifying,
            "required_stages": list(required),
            "evidence": {
                name: {field: rows[name][field] for field in _EVIDENCE_FIELDS}
                for name, _visible, _proposed in STAGES
                if name in rows
            },
        })
    return measurements
