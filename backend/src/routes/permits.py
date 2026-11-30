from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from src.constants import Action
from src.database import engine
from src.repositories.audit import record
from src.repositories.trial_table import read as read_trial_table
from src.repositories.trial_table import update as update_trial_table
from src.repositories.permits import PermitDenied, history, issue, latest
from src.repositories.registrations import list_registrations
from src.schemas.jobs import PermitRequest, TrialTableUpdate
from src.security.access import Actor, actor, can_write, is_admin


router = APIRouter(tags=["permits"])


@router.get("/api/trial-table")
def trial_table(current: Actor = Depends(actor)):
    return read_trial_table()


@router.put("/api/trial-table")
def replace_trial_table(body: TrialTableUpdate, current: Actor = Depends(is_admin)):
    """Install a trial-table shape. A changed shape invalidates every client's
    evidence, while an unchanged shape is a no-op."""
    with engine.begin() as connection:
        row = update_trial_table(body.columns, body.default_access_code, current.email)
        record(connection, current.email, Action.TABLE_UPDATED, row["id"])
    return row


@router.get("/api/registrations", dependencies=[Depends(actor)])
def registrations():
    return {"items": list_registrations()}


def _denial(denial: PermitDenied) -> JSONResponse:
    return JSONResponse({"reason": denial.reason, "detail": denial.detail}, status_code=409)


@router.post("/api/permits", status_code=201)
def issue_permit(body: PermitRequest, current: Actor = Depends(can_write)):
    """Issue an exposure permit only if the registered version and the current
    trial table both match the client's qualifying measurement."""
    try:
        return issue(body.client, body.rollout_ticket, current.email)
    except PermitDenied as denial:
        return _denial(denial)


@router.get("/api/permits", dependencies=[Depends(actor)])
def permits(
    client: str | None = Query(None), ticket: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
):
    items = history(client=client, ticket=ticket)
    return {"items": items[offset:offset + limit], "limit": limit, "offset": offset}


@router.get("/api/permits/{client}", dependencies=[Depends(actor)])
def client_permit(client: str):
    """Read back the latest issued permit for one client."""
    row = latest(client)
    if row is None:
        raise HTTPException(404, "No permit has been issued for this client")
    return row

