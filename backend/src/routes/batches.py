from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from src.repositories.batches import create_batch, list_batches, read_batch
from src.repositories.trial_table import read as read_trial_table
from src.schemas.jobs import BatchCreate
from src.security.access import Actor, actor, can_write


router = APIRouter(prefix="/api/batches", tags=["inputs"])


@router.get("", dependencies=[Depends(actor)])
def batches(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return {"items": list_batches(limit, offset), "limit": limit, "offset": offset}


@router.get("/{batch_id}", dependencies=[Depends(actor)])
def batch(batch_id: UUID):
    value = read_batch(str(batch_id))
    if value is None:
        raise HTTPException(404, "Input batch not found")
    return value


@router.post("", status_code=201)
def create(body: BatchCreate, current: Actor = Depends(can_write)):
    # ``default_access_code`` is an optional echo of the live trial-table
    # default. A batch that disagrees was authored against a stale table, so it
    # is rejected rather than silently measured against the wrong default.
    stated = body.data.default_access_code
    if stated is not None and stated != read_trial_table()["default_access_code"]:
        raise HTTPException(
            409, "default_access_code disagrees with the current trial table; retest before submitting"
        )
    return create_batch(body.label, body.data.model_dump(mode="json"), current.email)
