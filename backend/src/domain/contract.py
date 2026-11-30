from .inputs import Client


BASE_COLUMNS = ("door_id", "label_text")
ALL_COLUMNS = (*BASE_COLUMNS, "access_code")


def predict(client: Client, visible: bool) -> dict:
    exposed = ALL_COLUMNS if visible else BASE_COLUMNS
    actual_read = list(exposed) if client.read_style == "star" else client.read_columns
    read_ok = actual_read == client.read_columns
    write_columns = tuple(client.write_columns)
    if client.write_style == "none":
        write_status = "no_write"
    elif client.write_style == "positional" and len(write_columns) != len(exposed):
        write_status = "wrong_value_count"
    elif client.write_style == "positional" and write_columns != exposed:
        write_status = "misbound_values"
    elif "access_code" not in write_columns:
        write_status = "accepted_defaults_access_code"
    else:
        write_status = "accepted_explicit_access_code"
    return {
        "columns": actual_read,
        "read_matches": read_ok,
        "write_status": write_status,
        "compatible": read_ok and write_status not in ("wrong_value_count", "misbound_values"),
    }
