from sqlalchemy import Connection, text

from .inputs import Door


CREATE = text("""
    CREATE TEMPORARY TABLE plaque_rollout_trial(
        door_id VARCHAR(80) PRIMARY KEY,
        label_text VARCHAR(80) NOT NULL,
        access_code VARCHAR(80) NOT NULL INVISIBLE DEFAULT 'UNASSIGNED'
    ) ENGINE=InnoDB
""")
DROP = text("DROP TEMPORARY TABLE IF EXISTS plaque_rollout_trial")
INSERT_REPRESENTATIVE = text("""
    INSERT INTO plaque_rollout_trial(door_id,label_text,access_code)
    VALUES (:door_id,:label_text,:access_code)
""")
SHOW_STAR = text("SELECT * FROM plaque_rollout_trial WHERE door_id=:door_id")


def load(connection: Connection, representative: Door) -> None:
    connection.execute(CREATE)
    connection.execute(INSERT_REPRESENTATIVE, representative.model_dump())


def set_visibility(connection: Connection, visible: bool):
    syntax = "VISIBLE" if visible else "INVISIBLE"
    connection.execute(text(f"ALTER TABLE plaque_rollout_trial ALTER COLUMN access_code SET {syntax}"))


def set_sandbox_default(connection: Connection, value: str) -> None:
    connection.execute(
        text("ALTER TABLE plaque_rollout_trial ALTER COLUMN access_code SET DEFAULT :access_code"),
        {"access_code": value},
    )
