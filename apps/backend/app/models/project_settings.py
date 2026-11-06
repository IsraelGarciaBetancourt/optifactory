from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class ProjectUnits(Base):
    __tablename__ = "project_units"
    __table_args__ = (CheckConstraint("id = 1", name="ck_project_units_singleton"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    time_unit: Mapped[str] = mapped_column(String(24), nullable=False, default="unconfirmed")
    quantity_unit: Mapped[str] = mapped_column(String(24), nullable=False, default="unconfirmed")
