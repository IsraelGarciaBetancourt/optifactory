"""Normalized, versioned domain tables consumed by optimization modules."""

from sqlalchemy import CheckConstraint, Column, ForeignKey, ForeignKeyConstraint, Index, Integer, Numeric, String, Table, Uuid

from app.db.base import Base

metadata = Base.metadata


def dataset_fk() -> Column:
    return Column("dataset_id", Uuid, ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True)


products = Table("products", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True))
markets = Table("markets", metadata, dataset_fk(), Column("market_code", String(64), primary_key=True))
customers = Table("customers", metadata, dataset_fk(), Column("customer_code", String(64), primary_key=True))
machines = Table("machines", metadata, dataset_fk(), Column("machine_code", String(64), primary_key=True))
periods = Table(
    "periods", metadata, dataset_fk(), Column("period", Integer, primary_key=True),
    CheckConstraint("period > 0", name="ck_periods_positive"),
)
stages = Table(
    "stages", metadata, dataset_fk(), Column("stage", Integer, primary_key=True),
    CheckConstraint("stage > 0", name="ck_stages_positive"),
)
contracts = Table(
    "contracts", metadata, dataset_fk(), Column("contract_code", String(64), primary_key=True),
    Column("flexibility", Numeric(20, 10), primary_key=True),
    CheckConstraint("flexibility >= 0 AND flexibility <= 1", name="ck_contracts_flexibility"),
)
scenarios = Table(
    "scenarios", metadata, dataset_fk(), Column("scenario", Integer, primary_key=True),
    Column("source_probability", Numeric(24, 16), nullable=False),
    Column("normalized_probability", Numeric(24, 16), nullable=False),
    CheckConstraint("scenario > 0", name="ck_scenarios_positive"),
    CheckConstraint("source_probability >= 0 AND source_probability <= 1", name="ck_scenarios_source_probability"),
    CheckConstraint("normalized_probability >= 0 AND normalized_probability <= 1", name="ck_scenarios_normalized_probability"),
)

product_markets = Table(
    "product_markets", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("market_code", String(64), primary_key=True),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
)
customer_markets = Table(
    "customer_markets", metadata, dataset_fk(), Column("customer_code", String(64), primary_key=True),
    Column("market_code", String(64), primary_key=True),
    ForeignKeyConstraint(["dataset_id", "customer_code"], ["customers.dataset_id", "customers.customer_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
)
product_customers = Table(
    "product_customers", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("customer_code", String(64), primary_key=True),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "customer_code"], ["customers.dataset_id", "customers.customer_code"], ondelete="CASCADE"),
)
product_stages = Table(
    "product_stages", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("stage", Integer, primary_key=True), Column("sequence_order", Integer, nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "stage"], ["stages.dataset_id", "stages.stage"], ondelete="CASCADE"),
    CheckConstraint("sequence_order > 0", name="ck_product_stages_order"),
)
product_machines = Table(
    "product_machines", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("machine_code", String(64), primary_key=True),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "machine_code"], ["machines.dataset_id", "machines.machine_code"], ondelete="CASCADE"),
)

machine_capacities = Table(
    "machine_capacities", metadata, dataset_fk(), Column("machine_code", String(64), primary_key=True),
    Column("period", Integer, primary_key=True), Column("regular_time", Numeric(24, 8), nullable=False),
    Column("overtime", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "machine_code"], ["machines.dataset_id", "machines.machine_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "period"], ["periods.dataset_id", "periods.period"], ondelete="CASCADE"),
    CheckConstraint("regular_time >= 0 AND overtime >= 0", name="ck_machine_capacities_nonnegative"),
)
operation_times = Table(
    "operation_times", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("machine_code", String(64), primary_key=True), Column("production_time", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "machine_code"], ["machines.dataset_id", "machines.machine_code"], ondelete="CASCADE"),
    CheckConstraint("production_time >= 0", name="ck_operation_times_nonnegative"),
)
overtime_costs = Table(
    "overtime_costs", metadata, dataset_fk(), Column("machine_code", String(64), primary_key=True),
    Column("cost", Numeric(24, 8), nullable=False), Column("incremental_cost", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "machine_code"], ["machines.dataset_id", "machines.machine_code"], ondelete="CASCADE"),
    CheckConstraint("cost >= 0 AND incremental_cost >= 0", name="ck_overtime_costs_nonnegative"),
)
product_lot_costs = Table(
    "product_lot_costs", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("minimum_lot_size", Numeric(24, 8), nullable=False), Column("cost", Numeric(24, 8), nullable=False),
    Column("initial_end_stock", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    CheckConstraint("minimum_lot_size >= 0 AND cost >= 0 AND initial_end_stock >= 0", name="ck_product_lot_costs_nonnegative"),
)
holding_costs = Table(
    "holding_costs", metadata, dataset_fk(), Column("holding_cost", Numeric(24, 12), nullable=False),
    CheckConstraint("holding_cost >= 0", name="ck_holding_costs_nonnegative"),
)

non_contract_prices = Table(
    "non_contract_prices", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("market_code", String(64), primary_key=True), Column("period", Integer, primary_key=True),
    Column("sales_price", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "period"], ["periods.dataset_id", "periods.period"], ondelete="CASCADE"),
    CheckConstraint("sales_price >= 0", name="ck_non_contract_prices_nonnegative"),
)
non_contract_demands = Table(
    "non_contract_demands", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("market_code", String(64), primary_key=True), Column("period", Integer, primary_key=True),
    Column("scenario", Integer, primary_key=True), Column("demand", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "period"], ["periods.dataset_id", "periods.period"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "scenario"], ["scenarios.dataset_id", "scenarios.scenario"], ondelete="CASCADE"),
    CheckConstraint("demand >= 0", name="ck_non_contract_demands_nonnegative"),
)
contract_forecasts = Table(
    "contract_forecasts", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("customer_code", String(64), primary_key=True), Column("period", Integer, primary_key=True),
    Column("forecast", Numeric(24, 8), nullable=False), Column("market_code", String(64), nullable=False),
    Column("base_sales_price", Numeric(24, 8), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "customer_code"], ["customers.dataset_id", "customers.customer_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "period"], ["periods.dataset_id", "periods.period"], ondelete="CASCADE"),
    CheckConstraint("forecast >= 0 AND base_sales_price >= 0", name="ck_contract_forecasts_nonnegative"),
)
contract_demands = Table(
    "contract_demands", metadata, dataset_fk(), Column("product_code", String(64), primary_key=True),
    Column("customer_code", String(64), primary_key=True), Column("period", Integer, primary_key=True),
    Column("scenario", Integer, primary_key=True), Column("demand", Numeric(24, 8), nullable=False),
    Column("market_code", String(64), nullable=False),
    ForeignKeyConstraint(["dataset_id", "product_code"], ["products.dataset_id", "products.product_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "customer_code"], ["customers.dataset_id", "customers.customer_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "market_code"], ["markets.dataset_id", "markets.market_code"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "period"], ["periods.dataset_id", "periods.period"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "scenario"], ["scenarios.dataset_id", "scenarios.scenario"], ondelete="CASCADE"),
    CheckConstraint("demand >= 0", name="ck_contract_demands_nonnegative"),
)
contract_discounts = Table(
    "contract_discounts", metadata, dataset_fk(), Column("contract_code", String(64), primary_key=True),
    Column("customer_code", String(64), primary_key=True), Column("flexibility", Numeric(20, 10), primary_key=True),
    Column("discount", Numeric(20, 10), nullable=False),
    ForeignKeyConstraint(["dataset_id", "contract_code", "flexibility"], ["contracts.dataset_id", "contracts.contract_code", "contracts.flexibility"], ondelete="CASCADE"),
    ForeignKeyConstraint(["dataset_id", "customer_code"], ["customers.dataset_id", "customers.customer_code"], ondelete="CASCADE"),
    CheckConstraint("discount >= 0 AND discount <= 1", name="ck_contract_discounts_probability"),
)

Index("ix_machine_capacities_period", machine_capacities.c.dataset_id, machine_capacities.c.period)
Index("ix_non_contract_demands_period_scenario", non_contract_demands.c.dataset_id, non_contract_demands.c.period, non_contract_demands.c.scenario)
Index("ix_contract_demands_period_scenario", contract_demands.c.dataset_id, contract_demands.c.period, contract_demands.c.scenario)
Index("ix_contract_forecasts_period", contract_forecasts.c.dataset_id, contract_forecasts.c.period)

DOMAIN_TABLES = (
    products, markets, customers, periods, machines, stages, contracts, scenarios,
    product_markets, customer_markets, product_customers, product_stages, product_machines,
    machine_capacities, operation_times, overtime_costs, product_lot_costs, holding_costs,
    non_contract_prices, non_contract_demands, contract_forecasts, contract_demands, contract_discounts,
)
