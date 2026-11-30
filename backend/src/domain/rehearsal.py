from sqlalchemy import Engine

from .contract import predict
from .inputs import Payload
from .mysql_probe import exercise
from .mysql_table import DROP, load, set_sandbox_default, set_visibility


STAGES = (
    ("hidden_current", False, False),
    ("visible_current", True, False),
    ("hidden_upgraded", False, True),
    ("visible_upgraded", True, True),
    ("hidden_rollback", False, True),
)


def run_stages(payload: Payload, db: Engine) -> list[dict]:
    with db.connect() as connection:
        try:
            load(connection, payload.representative)
            set_sandbox_default(connection, payload.default_access_code)
            stages = []
            for stage, visible, proposed in STAGES:
                set_visibility(connection, visible)
                rows = []
                for consumer in payload.consumers:
                    client = consumer.proposed if proposed and consumer.proposed else consumer.current
                    actual = exercise(connection, client, payload.representative, payload.default_access_code)
                    if actual != predict(client, visible):
                        raise ValueError(f"Python and MySQL disagree on {stage} contract {client.name}")
                    rows.append({
                        "consumer": client.name, "contract": "proposed" if client is consumer.proposed else "current",
                        **actual,
                    })
                stages.append({
                    "stage": stage, "blockers": [row["consumer"] for row in rows if not row["compatible"]],
                    "contracts": rows,
                })
            return stages
        finally:
            connection.execute(DROP)
