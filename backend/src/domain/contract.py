from .inputs import ACCESS_CODE_COLUMN, Client


def exposed_columns(columns, visible: bool) -> list[str]:
    """Columns a wildcard read observes, in table order, for one visibility.

    Positional writes bind to exactly this list, so it is the shared basis for
    both read and write prediction.
    """
    return [column for column in columns if visible or column != ACCESS_CODE_COLUMN]


def predict(client: Client, visible: bool, columns) -> dict:
    """Predict what a client observes against the trial table.

    ``columns`` is the table's ordered column list, so wildcard reads and
    positional writes are predicted in that exact order.
    """
    exposed = exposed_columns(columns, visible)
    actual_read = list(exposed) if client.read_style == "star" else client.read_columns
    read_ok = actual_read == client.read_columns
    write_columns = tuple(client.write_columns)
    if client.write_style == "none":
        write_status = "no_write"
    elif client.write_style == "positional" and len(write_columns) != len(exposed):
        write_status = "wrong_value_count"
    elif client.write_style == "positional" and write_columns != tuple(exposed):
        write_status = "misbound_values"
    elif ACCESS_CODE_COLUMN not in write_columns:
        write_status = "accepted_defaults_access_code"
    else:
        write_status = "accepted_explicit_access_code"
    return {
        "columns": actual_read,
        "read_matches": read_ok,
        "write_status": write_status,
        "compatible": read_ok and write_status not in ("wrong_value_count", "misbound_values"),
    }
