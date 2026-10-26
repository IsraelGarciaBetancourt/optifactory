from dataclasses import dataclass
from typing import Any

CONTRACT_VERSION = "cable_dataset_v1"


@dataclass(frozen=True)
class ColumnContract:
    name: str
    logical_type: str


@dataclass(frozen=True)
class TableContract:
    sheet_name: str
    source_table_name: str
    columns: tuple[ColumnContract, ...]
    natural_key: tuple[str, ...]
    expected_rows: int | None = None
    column_variants: tuple[tuple[ColumnContract, ...], ...] = ()
    default_values: tuple[tuple[str, Any], ...] = ()


def columns(*items: tuple[str, str]) -> tuple[ColumnContract, ...]:
    return tuple(ColumnContract(name, logical_type) for name, logical_type in items)


TABLE_CONTRACTS: tuple[TableContract, ...] = (
    TableContract("Sets", "Products", columns(("Product", "code")), ("Product",), 5),
    TableContract("Sets", "Markets", columns(("Market", "code")), ("Market",), 2),
    TableContract("Sets", "Customers", columns(("Customer", "code")), ("Customer",), 1),
    TableContract("Sets", "Periods", columns(("N_periods", "positive_integer")), ("N_periods",), 1),
    TableContract("Sets", "Products_Markets", columns(("Product", "code"), ("Market", "code")), ("Product", "Market"), 8),
    TableContract("Sets", "Customers_Markets", columns(("Customer", "code"), ("Market", "code")), ("Customer", "Market"), 1),
    TableContract("Sets", "Products_Customers", columns(("Product", "code"), ("Customer", "code")), ("Product", "Customer"), 5),
    TableContract("Sets", "Machines", columns(("Machine", "code")), ("Machine",), 14),
    TableContract("Sets", "Stages", columns(("Stage", "positive_integer")), ("Stage",), 13),
    TableContract("Sets", "Products_Stages", columns(("Product", "code"), ("Stage", "positive_integer"), ("Order", "positive_integer")), ("Product", "Stage"), 32),
    TableContract("Sets", "Products_Machines", columns(("Product", "code"), ("Machine", "code")), ("Product", "Machine"), 32),
    TableContract("Sets", "Contracts", columns(("Contract", "code"), ("Flexibility", "probability")), ("Contract", "Flexibility"), 5),
    TableContract("Sets", "Scenarios", columns(("Scenarios", "positive_integer"), ("Probability", "probability")), ("Scenarios",), 6),
    TableContract("Operations", "Op_Capacities", columns(("Machine", "code"), ("Period", "positive_integer"), ("Regular time", "nonnegative_decimal"), ("Overtime", "nonnegative_decimal")), ("Machine", "Period"), 168),
    TableContract("Operations", "Op_Times_Costs", columns(("Product", "code"), ("Machine", "code"), ("Production time", "nonnegative_decimal")), ("Product", "Machine"), 32),
    TableContract("Operations", "Op_Overtime_Costs", columns(("Machine", "code"), ("Cost", "nonnegative_decimal"), ("Incremental cost", "nonnegative_decimal")), ("Machine",), 14),
    TableContract(
        "Operations",
        "Op_Products_Lots_Costs",
        columns(
            ("Product", "code"),
            ("Minimum lot size", "nonnegative_decimal"),
            ("Cost", "nonnegative_decimal"),
            ("Initial_end_stock", "nonnegative_decimal"),
        ),
        ("Product",),
        5,
        column_variants=(
            columns(("Product", "code"), ("Cost", "nonnegative_decimal"), ("Initial_end_stock", "nonnegative_decimal")),
        ),
        default_values=(("Minimum lot size", "0"),),
    ),
    TableContract("Operations", "Op_Holding_Costs", columns(("Holding cost", "nonnegative_decimal")), ("Holding cost",), 1),
    TableContract("Sales", "Details_NonContract_Demands", columns(("Product", "code"), ("Market", "code"), ("Period", "positive_integer"), ("Sales price", "nonnegative_decimal")), ("Product", "Market", "Period"), 96),
    TableContract("Sales", "Sales_NonContract_Demands", columns(("Product", "code"), ("Market", "code"), ("Period", "positive_integer"), ("Scenario", "positive_integer"), ("Demand", "nonnegative_decimal")), ("Product", "Market", "Period", "Scenario"), 576),
    TableContract("Sales", "Forecast_Contract_Demands", columns(("Product", "code"), ("Customer", "code"), ("Period", "positive_integer"), ("Forecast", "nonnegative_decimal"), ("Market", "code"), ("Base Sales Price", "nonnegative_decimal")), ("Product", "Customer", "Period"), 60),
    TableContract("Sales", "Sales_Contract_Demands", columns(("Product", "code"), ("Customer", "code"), ("Period", "positive_integer"), ("Scenario", "positive_integer"), ("Demand", "nonnegative_decimal"), ("Market", "code")), ("Product", "Customer", "Period", "Scenario"), 360),
    TableContract("Sales", "Discount", columns(("Contract", "code"), ("Customer", "code"), ("Flexibility", "probability"), ("Discount", "probability")), ("Contract", "Customer", "Flexibility"), 5),
)

CONTRACT_BY_TABLE = {contract.source_table_name: contract for contract in TABLE_CONTRACTS}
