def decide(stages: list[dict]) -> dict:
    blockers = {stage["stage"]: stage["blockers"] for stage in stages}
    if blockers["hidden_current"]:
        status = "hold_incompatible_live_contract"
    elif blockers["hidden_upgraded"] or blockers["hidden_rollback"]:
        status = "hold_upgrade_or_rollback"
    elif blockers["visible_upgraded"]:
        status = "keep_hidden_until_upgrade"
    else:
        status = "exposure_rehearsal_passed"
    return {
        "status": status,
        "can_upgrade_while_hidden": not blockers["hidden_current"] and not blockers["hidden_upgraded"],
        "can_rehide_after_upgrade": not blockers["hidden_rollback"],
        "immediate_exposure_blockers": blockers["visible_current"],
        "post_upgrade_exposure_blockers": blockers["visible_upgraded"],
    }
