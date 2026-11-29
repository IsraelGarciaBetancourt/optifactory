from sqlalchemy.orm import Session


def get_project_units(_db: Session | None = None) -> dict[str, str]:
    """Return the fixed project convention through the existing run-snapshot interface."""
    return {"currency": "USD", "time_unit": "seconds", "quantity_unit": "meters"}
