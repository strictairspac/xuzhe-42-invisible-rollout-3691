from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from .inputs import Client, Door
from .mysql_table import SHOW_STAR


GET_WRITTEN = text("""
    SELECT door_id, label_text, access_code FROM plaque_rollout_trial
    WHERE door_id <> :representative
""")
RESET = text("DELETE FROM plaque_rollout_trial WHERE door_id <> :representative")


def read_contract(connection: Connection, client: Client, representative: Door) -> dict:
    query = SHOW_STAR
    if client.read_style == "named":
        select = ",".join(client.read_columns)
        query = text(f"SELECT {select} FROM plaque_rollout_trial WHERE door_id=:door_id")
    result = connection.execute(query, {"door_id": representative.door_id})
    columns = list(result.keys())
    contents = dict(result.mappings().one())
    prototype = representative.model_dump()
    if any(contents[column] != prototype[column] for column in columns):
        raise ValueError("sample row changed during MySQL contract rehearsal")
    return {"columns": columns, "read_matches": columns == client.read_columns}


def write_contract(connection: Connection, client: Client, representative: Door, default: str) -> str:
    if client.write_style == "none":
        return "no_write"
    reserved = {default, representative.door_id}
    mock_access = next(code for code in ("DRY-RUN-CODE", "ALT-ACCESS", "DEMO-ACCESS") if code not in reserved)
    expected = {
        "door_id": "DRY-RUN-DOOR" if representative.door_id != "DRY-RUN-DOOR" else "ALT-DRY-RUN",
        "label_text": "PLAQUE MOCK 9",
        "access_code": mock_access,
    }
    tested = client.write_columns
    columns = f"({','.join(tested)})" if client.write_style == "named" else ""
    values = ",".join(f":{column}" for column in tested)
    try:
        connection.execute(
            text(f"INSERT INTO plaque_rollout_trial {columns} VALUES ({values})"),
            {column: expected[column] for column in tested},
        )
    except DBAPIError as error:
        if error.orig.args[0] == 1136:
            return "wrong_value_count"
        raise
    try:
        stored = dict(connection.execute(GET_WRITTEN, {"representative": representative.door_id}).mappings().one())
    finally:
        connection.execute(RESET, {"representative": representative.door_id})
    if any(stored[column] != expected[column] for column in tested):
        return "misbound_values"
    if "access_code" in tested:
        return "accepted_explicit_access_code"
    if stored["access_code"] != default:
        raise ValueError("the write omitted access_code but MySQL did not apply the configured default")
    return "accepted_defaults_access_code"


def exercise(connection: Connection, client: Client, representative: Door, default: str) -> dict:
    read = read_contract(connection, client, representative)
    write = write_contract(connection, client, representative, default)
    return {
        **read, "write_status": write,
        "compatible": read["read_matches"] and write not in ("wrong_value_count", "misbound_values"),
    }
