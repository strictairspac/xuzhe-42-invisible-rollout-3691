_BASE = ["door_id", "label_text"]
_FULL = [*_BASE, "access_code"]


def _panel(read, columns, write, writes) -> dict:
    return {
        "name": "PRINT-PANEL", "read_style": read, "read_columns": columns,
        "write_style": write, "write_columns": writes,
    }


SAMPLE = {
    "rollout_ticket": "PLAQUE-ACCESS-1129",
    "default_access_code": "PENDING",
    "representative": {"door_id": "HALL-N4", "label_text": "北四门", "access_code": "ACCESS-N4"},
    "consumers": [
        {"current": _panel("star", _BASE, "positional", _BASE),
         "proposed": _panel("named", _FULL, "named", _FULL)},
        {"current": {
            "name": "WAYFINDING", "read_style": "named", "read_columns": ["access_code", "door_id"],
            "write_style": "none", "write_columns": [],
        }},
    ],
}

# The access-code default the demo trial table starts with, so a freshly
# seeded environment can rehearse the sample without retesting.
SAMPLE_DEFAULT_ACCESS_CODE = SAMPLE["default_access_code"]
