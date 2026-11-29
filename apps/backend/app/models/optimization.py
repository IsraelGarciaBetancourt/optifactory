import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


JSONType = JSON().with_variant(JSONB, "postgresql")


class OptimizationRun(Base):
    __tablename__ = "optimization_runs"
    __table_args__ = (Index("ix_optimization_runs_dataset_created", "dataset_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    scenario: Mapped[int] = mapped_column(Integer)
    contract_code: Mapped[str] = mapped_column(String(64))
    flexibility: Mapped[Decimal] = mapped_column(Numeric(20, 10))
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    phase: Mapped[str] = mapped_column(String(64), default="queued")
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    solver_name: Mapped[str] = mapped_column(String(64), default="HiGHS")
    solver_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    solver_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    objective_value: Mapped[Decimal | None] = mapped_column(Numeric(28, 8), nullable=True)
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    product_plans: Mapped[list["OptimizationProductPlan"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="OptimizationProductPlan.period, OptimizationProductPlan.product_code"
    )
    machine_plans: Mapped[list["OptimizationMachinePlan"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="OptimizationMachinePlan.period, OptimizationMachinePlan.machine_code"
    )
    market_sales: Mapped[list["OptimizationMarketSale"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="OptimizationMarketSale.period, OptimizationMarketSale.product_code, OptimizationMarketSale.market_code"
    )


class OptimizationProductPlan(Base):
    __tablename__ = "optimization_product_plans"
    __table_args__ = (UniqueConstraint("run_id", "product_code", "period", name="uq_optimization_product_period"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("optimization_runs.id", ondelete="CASCADE"), index=True)
    product_code: Mapped[str] = mapped_column(String(64))
    period: Mapped[int] = mapped_column(Integer)
    production: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    contract_demand: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    non_contract_sales: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    ending_inventory: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    contract_revenue: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    non_contract_revenue: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    product_cost: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    holding_cost: Mapped[Decimal] = mapped_column(Numeric(28, 8))

    run: Mapped[OptimizationRun] = relationship(back_populates="product_plans")


class OptimizationMachinePlan(Base):
    __tablename__ = "optimization_machine_plans"
    __table_args__ = (UniqueConstraint("run_id", "machine_code", "period", name="uq_optimization_machine_period"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("optimization_runs.id", ondelete="CASCADE"), index=True)
    machine_code: Mapped[str] = mapped_column(String(64))
    period: Mapped[int] = mapped_column(Integer)
    regular_capacity: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    overtime_capacity: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    regular_used: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    overtime_used: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    utilization_pct: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    machine_cost: Mapped[Decimal] = mapped_column(Numeric(28, 8))

    run: Mapped[OptimizationRun] = relationship(back_populates="machine_plans")


class OptimizationMarketSale(Base):
    __tablename__ = "optimization_market_sales"
    __table_args__ = (
        UniqueConstraint("run_id", "product_code", "market_code", "period", name="uq_optimization_market_sale"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("optimization_runs.id", ondelete="CASCADE"), index=True)
    product_code: Mapped[str] = mapped_column(String(64))
    market_code: Mapped[str] = mapped_column(String(64))
    period: Mapped[int] = mapped_column(Integer)
    available_demand: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    accepted_sales: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(28, 8))
    revenue: Mapped[Decimal] = mapped_column(Numeric(28, 8))

    run: Mapped[OptimizationRun] = relationship(back_populates="market_sales")


class StochasticAnalysisRun(Base):
    __tablename__ = "stochastic_analysis_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType)
    results: Mapped[dict[str, Any]] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
