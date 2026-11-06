from sqlalchemy.orm import Session
from app.models.project_settings import ProjectUnits


def get_project_units(db: Session) -> dict[str, str]:
    settings = db.get(ProjectUnits, 1)
    return {"currency": "USD", "time_unit": settings.time_unit if settings else "unconfirmed",
            "quantity_unit": settings.quantity_unit if settings else "unconfirmed"}
