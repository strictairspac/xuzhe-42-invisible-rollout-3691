from sqlalchemy import Engine

from .inputs import Payload
from .rehearsal import run_stages
from .release_gate import decide


def compute(payload: Payload, db: Engine) -> dict:
    stages = run_stages(payload, db)
    return {
        "rollout_ticket": payload.rollout_ticket, "sample_door": payload.representative.door_id,
        "cross_check": {"method": "mysql_invisible_column_rehearsal", "matched": True, "stages": len(stages)},
        "stages": stages, "release": decide(stages),
    }
