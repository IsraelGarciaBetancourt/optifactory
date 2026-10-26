from pathlib import Path

from app.etl.contracts.cable_dataset_v1 import TABLE_CONTRACTS
from app.etl.inspection import inspect_workbook
from app.etl.materialize import TARGET_TABLE_BY_SOURCE
from app.etl.service import build_workbook_preview, transform_value
from app.models.domain import DOMAIN_TABLES


SAMPLE_FILE = Path(__file__).resolve().parents[3] / "docs" / "Data_de_Prueba" / "Data_Short.xlsx"
REAL_FILE = Path(__file__).resolve().parents[3] / "docs" / "Data_de_Prueba" / "Data.xlsx"


def test_sample_workbook_matches_the_contract() -> None:
    inspection = inspect_workbook(SAMPLE_FILE)

    discovered = {(table.sheet_name, table.source_table_name) for table in inspection.tables}
    expected = {(contract.sheet_name, contract.source_table_name) for contract in TABLE_CONTRACTS}

    assert inspection.sheets == ("Sets", "Operations", "Sales")
    assert discovered == expected
    assert sum(table.cell_range.data_row_count for table in inspection.tables) == 1_442
    assert sum(len(cells) for cells in inspection.formula_cells.values()) == 7


def test_transformations_preserve_codes_and_decimals() -> None:
    assert transform_value(330, "code") == "330"
    assert transform_value(" M2 ", "code") == "M2"
    assert transform_value(12, "positive_integer") == 12
    assert transform_value(1.7944999999999995, "nonnegative_decimal") == "1.7944999999999995"


def test_preview_returns_the_first_ten_transformed_rows_per_table() -> None:
    preview = build_workbook_preview(SAMPLE_FILE)
    scenarios = next(table for table in preview["tables"] if table["source_table_name"] == "Scenarios")
    capacities = next(table for table in preview["tables"] if table["source_table_name"] == "Op_Capacities")

    assert preview["can_confirm"] is True
    assert preview["table_count"] == 23
    assert preview["total_rows"] == 1_442
    assert scenarios["physical_target_table"] == "scenarios"
    assert scenarios["sample_rows"][0]["Scenarios"] == 1
    assert scenarios["sample_rows"][0]["Probability"] == "0.17"
    assert len(capacities["sample_rows"]) == 10


def test_every_source_table_has_a_normalized_target() -> None:
    assert set(TARGET_TABLE_BY_SOURCE) == {contract.source_table_name for contract in TABLE_CONTRACTS}
    assert set(TARGET_TABLE_BY_SOURCE.values()) == {table.name for table in DOMAIN_TABLES}


def test_real_workbook_defaults_missing_minimum_lot_size() -> None:
    preview = build_workbook_preview(REAL_FILE)
    lots = next(table for table in preview["tables"] if table["source_table_name"] == "Op_Products_Lots_Costs")

    assert preview["can_confirm"] is True
    assert any(
        issue["severity"] == "warning" and "Minimum lot size" in issue["message"]
        for issue in preview["issues"]
    )
    assert lots["columns"][1]["name"] == "Minimum lot size"
    assert lots["sample_rows"][0]["Minimum lot size"] == "0"
