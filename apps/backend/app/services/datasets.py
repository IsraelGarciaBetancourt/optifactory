from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.etl import Dataset, DatasetImport


class NoActiveDatasetError(LookupError):
    """Raised when a domain module is requested without an active dataset."""


def get_active_dataset(db: Session) -> tuple[Dataset, DatasetImport]:
    dataset_row = db.execute(
        select(Dataset, DatasetImport)
        .join(DatasetImport, DatasetImport.id == Dataset.source_import_id)
        .where(Dataset.is_active.is_(True))
        .order_by(Dataset.created_at.desc())
        .limit(1)
    ).one_or_none()
    if dataset_row is None:
        raise NoActiveDatasetError("No hay un dataset activo para consultar este módulo.")
    return dataset_row
