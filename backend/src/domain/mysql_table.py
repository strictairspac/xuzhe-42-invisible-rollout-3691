import re

from sqlalchemy import Connection, text

from .inputs import Door

_TABLE = "plaque_rollout_trial"
_SAFE_TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9_-]*$")

# Column definitions keyed by name. The order these appear in the CREATE
# statement is the table's column order, which wildcard reads and positional
# writes both observe.
_DEFINITIONS = {
    "door_id": "VARCHAR(80) PRIMARY KEY",
    "label_text": "VARCHAR(80) NOT NULL",
}

INSERT_REPRESENTATIVE = text(
    "INSERT INTO plaque_rollout_trial(door_id,label_text,access_code) "
    "VALUES (:door_id,:label_text,:access_code)"
)
SHOW_STAR = text("SELECT * FROM plaque_rollout_trial WHERE door_id=:door_id")
DROP = text(f"DROP TEMPORARY TABLE IF EXISTS {_TABLE}")


def _checked_default(value: str) -> str:
    if not _SAFE_TOKEN.fullmatch(value):
        raise ValueError("trial-table default must be a plain code token")
    return value


def _mariadb(connection: Connection) -> bool:
    return bool(getattr(connection.dialect, "is_mariadb", False))


def _access_definition(visible: bool, default: str, mariadb: bool = False) -> str:
    definition = f"access_code VARCHAR(80) NOT NULL DEFAULT '{_checked_default(default)}'"
    if visible:
        # MySQL accepts an explicit VISIBLE flag; MariaDB treats a column as
        # visible unless INVISIBLE is stated, so the flag is omitted there.
        return definition if mariadb else definition + " VISIBLE"
    return definition + " INVISIBLE"


def create_sql(columns, default: str, mariadb: bool = False) -> str:
    parts = []
    for column in columns:
        if column == "access_code":
            parts.append(_access_definition(visible=False, default=default, mariadb=mariadb))
        else:
            parts.append(f"{column} {_DEFINITIONS[column]}")
    return f"CREATE TEMPORARY TABLE {_TABLE}(" + ",".join(parts) + ") ENGINE=InnoDB"


def load(connection: Connection, representative: Door, columns, default: str) -> None:
    connection.execute(text(create_sql(columns, default, _mariadb(connection))))
    connection.execute(INSERT_REPRESENTATIVE, representative.model_dump())


def set_visibility(connection: Connection, visible: bool, default: str) -> None:
    if _mariadb(connection):
        # MariaDB supports INVISIBLE columns but not the SET VISIBLE syntax; its
        # equivalent restates the full column definition when toggling.
        statement = f"ALTER TABLE {_TABLE} MODIFY COLUMN " + _access_definition(
            visible, default, mariadb=True
        )
    else:
        visibility = "VISIBLE" if visible else "INVISIBLE"
        statement = f"ALTER TABLE {_TABLE} ALTER COLUMN access_code SET {visibility}"
    connection.execute(text(statement))
