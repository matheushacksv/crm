"""Build POST payloads for admin change forms with inline formsets."""


def inline_data(prefix: str, rows: list[dict], initial: int) -> dict:
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(rows)),
        f"{prefix}-INITIAL_FORMS": str(initial),
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            if value is True:
                value = "on"
            if value is not None and value is not False:
                data[f"{prefix}-{i}-{key}"] = str(value)
    return data


def membership_rows(memberships, *, parent: str, other: str, changes=None) -> list[dict]:
    """Rows for existing memberships. `parent` is the inline's FK field
    (company/user), `other` the editable FK. `changes` maps pk -> overrides."""
    changes = changes or {}
    rows = []
    for m in memberships:
        row = {
            "id": m.pk,
            parent: getattr(m, f"{parent}_id"),
            other: getattr(m, f"{other}_id"),
            "role": m.role,
        }
        row.update(changes.get(m.pk, {}))
        rows.append(row)
    return rows
