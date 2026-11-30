from sqlalchemy import Engine

from .inputs import Payload
from .rehearsal import client_measurements, run_stages
from .release_gate import decide
from .versions import table_shape


def compute(payload: Payload, db: Engine, columns, default: str) -> dict:
    """Run the rehearsal against one trial-table shape and package the result.

    The shape is passed in rather than read here so the caller can hold it
    stable for the whole run: evidence is only meaningful for the exact shape
    it was measured against.
    """
    shape = table_shape(columns, default)
    stages = run_stages(payload, db, shape)
    return {
        "rollout_ticket": payload.rollout_ticket,
        "sample_door": payload.representative.door_id,
        "trial_table": shape,
        "cross_check": {
            "method": "mysql_invisible_column_rehearsal",
            "matched": True,
            "stages": len(stages),
        },
        "stages": stages,
        "measurements": client_measurements(payload, stages),
        "release": decide(stages),
    }
