from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from itertools import islice
from pathlib import Path
from typing import Any
from uuid import UUID

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.etl.contracts.cable_dataset_v1 import CONTRACT_BY_TABLE, CONTRACT_VERSION, TABLE_CONTRACTS, TableContract
from app.etl.inspection import TableDescriptor, WorkbookInspectionError, inspect_workbook
from app.etl.materialize import TARGET_TABLE_BY_SOURCE, materialize_dataset
from app.etl.simulation_data import SHEETS as SIMULATION_SHEETS, SimulationDataError, read_simulation_data
from app.models.etl import Dataset, DatasetImport, DatasetRecord, ImportBlock, ImportValidationIssue

settings = get_settings()

REFERENCE_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("Products_Markets", "Product", "Products", "Product"),
    ("Products_Markets", "Market", "Markets", "Market"),
    ("Customers_Markets", "Customer", "Customers", "Customer"),
    ("Customers_Markets", "Market", "Markets", "Market"),
    ("Products_Customers", "Product", "Products", "Product"),
    ("Products_Customers", "Customer", "Customers", "Customer"),
    ("Products_Stages", "Product", "Products", "Product"),
    ("Products_Stages", "Stage", "Stages", "Stage"),
    ("Products_Machines", "Product", "Products", "Product"),
    ("Products_Machines", "Machine", "Machines", "Machine"),
    ("Op_Capacities", "Machine", "Machines", "Machine"),
    ("Op_Times_Costs", "Product", "Products", "Product"),
    ("Op_Times_Costs", "Machine", "Machines", "Machine"),
    ("Op_Overtime_Costs", "Machine", "Machines", "Machine"),
    ("Op_Products_Lots_Costs", "Product", "Products", "Product"),
    ("Details_NonContract_Demands", "Product", "Products", "Product"),
    ("Details_NonContract_Demands", "Market", "Markets", "Market"),
    ("Sales_NonContract_Demands", "Product", "Products", "Product"),
    ("Sales_NonContract_Demands", "Market", "Markets", "Market"),
    ("Sales_NonContract_Demands", "Scenario", "Scenarios", "Scenarios"),
    ("Forecast_Contract_Demands", "Product", "Products", "Product"),
    ("Forecast_Contract_Demands", "Customer", "Customers", "Customer"),
    ("Forecast_Contract_Demands", "Market", "Markets", "Market"),
    ("Sales_Contract_Demands", "Product", "Products", "Product"),
    ("Sales_Contract_Demands", "Customer", "Customers", "Customer"),
    ("Sales_Contract_Demands", "Market", "Markets", "Market"),
    ("Sales_Contract_Demands", "Scenario", "Scenarios", "Scenarios"),
    ("Discount", "Customer", "Customers", "Customer"),
    ("Discount", "Contract", "Contracts", "Contract"),
)


class ImportProcessingError(RuntimeError):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_raw(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)[:500]


def _decimal_string(value: Decimal) -> str:
    normalized = value.normalize()
    rendered = format(normalized, "f")
    return "0" if rendered in {"-0", ""} else rendered


def _as_decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("No se admite un valor booleano.")
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError) as error:
        raise ValueError("Se esperaba un valor numérico.") from error
    if not result.is_finite():
        raise ValueError("El número debe ser finito.")
    return result


def _as_code(value: Any) -> str:
    if value is None:
        raise ValueError("El código es obligatorio.")
    if isinstance(value, str):
        code = value.strip()
    elif isinstance(value, (int, Decimal)):
        code = str(value)
    elif isinstance(value, float):
        decimal = _as_decimal(value)
        code = str(int(decimal)) if decimal == decimal.to_integral_value() else _decimal_string(decimal)
    else:
        code = str(value).strip()
    if not code:
        raise ValueError("El código no puede estar vacío.")
    return code


def transform_value(value: Any, logical_type: str) -> str | int:
    if logical_type == "code":
        return _as_code(value)

    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("El valor es obligatorio.")
    decimal = _as_decimal(value)
    if logical_type in {"positive_integer"}:
        if decimal <= 0 or decimal != decimal.to_integral_value():
            raise ValueError("Se esperaba un entero positivo.")
        return int(decimal)
    if logical_type == "nonnegative_decimal":
        if decimal < 0:
            raise ValueError("El valor no puede ser negativo.")
        return _decimal_string(decimal)
    if logical_type == "probability":
        if decimal < 0 or decimal > 1:
            raise ValueError("La probabilidad debe estar entre 0 y 1.")
        return _decimal_string(decimal)
    raise ValueError(f"Tipo lógico no soportado: {logical_type}")


def _accepted_column_sets(contract: TableContract) -> tuple[tuple[str, ...], ...]:
    canonical = tuple(column.name for column in contract.columns)
    variants = tuple(tuple(column.name for column in variant) for variant in contract.column_variants)
    return (canonical, *variants)


def _default_values(contract: TableContract) -> dict[str, Any]:
    return dict(contract.default_values)


def build_workbook_preview(path: Path, *, sample_size: int = 10) -> dict[str, Any]:
    """Read only a small, transformed sample before an import is confirmed."""
    inspection = inspect_workbook(path)
    descriptors = {(item.sheet_name, item.source_table_name): item for item in inspection.tables}
    expected = {(item.sheet_name, item.source_table_name) for item in TABLE_CONTRACTS}
    issues: list[dict[str, str]] = []
    preview_tables: list[dict[str, Any]] = []

    for descriptor in inspection.tables:
        if (descriptor.sheet_name, descriptor.source_table_name) not in expected:
            issues.append({"severity": "warning", "message": f"La tabla {descriptor.source_table_name} no pertenece al contrato activo."})

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for contract in TABLE_CONTRACTS:
            descriptor = descriptors.get((contract.sheet_name, contract.source_table_name))
            if descriptor is None:
                issues.append({"severity": "fatal", "message": f"Falta la tabla requerida {contract.source_table_name}."})
                continue

            expected_columns = tuple(column.name for column in contract.columns)
            accepted_columns = _accepted_column_sets(contract)
            if descriptor.columns not in accepted_columns:
                issues.append({"severity": "fatal", "message": f"Los encabezados de {contract.source_table_name} no coinciden con el contrato."})
            elif descriptor.columns != expected_columns:
                defaults = _default_values(contract)
                issues.append(
                    {
                        "severity": "warning",
                        "message": f"Falta la columna {', '.join(name for name in expected_columns if name not in descriptor.columns)} en {contract.source_table_name}; se cargará con valores predeterminados.",
                        "details": {"expected": expected_columns, "actual": descriptor.columns, "defaults": defaults},
                    }
                )

            rows: list[dict[str, Any]] = []
            sheet = workbook[contract.sheet_name]
            header_indexes = {name: index for index, name in enumerate(descriptor.columns)}
            defaults = _default_values(contract)
            for row_number, cells in enumerate(
                sheet.iter_rows(
                    min_row=descriptor.cell_range.min_row + 1,
                    max_row=min(descriptor.cell_range.max_row, descriptor.cell_range.min_row + sample_size),
                    min_col=descriptor.cell_range.min_col,
                    max_col=descriptor.cell_range.max_col,
                    values_only=True,
                ),
                start=descriptor.cell_range.min_row + 1,
            ):
                transformed: dict[str, Any] = {"_source_row": row_number}
                for column in contract.columns:
                    if column.name in header_indexes:
                        value = cells[header_indexes[column.name]]
                    else:
                        value = defaults.get(column.name)
                    try:
                        transformed[column.name] = transform_value(value, column.logical_type)
                    except ValueError as error:
                        transformed[column.name] = None
                        issues.append({
                            "severity": "fatal",
                            "message": f"{contract.source_table_name}, fila {row_number}, columna {column.name}: {error}",
                        })
                rows.append(transformed)

            preview_tables.append(
                {
                    "sheet_name": contract.sheet_name,
                    "source_table_name": contract.source_table_name,
                    "physical_target_table": TARGET_TABLE_BY_SOURCE[contract.source_table_name],
                    "row_count": descriptor.cell_range.data_row_count,
                    "range": descriptor.cell_range.reference,
                    "columns": [{"name": column.name, "logical_type": column.logical_type} for column in contract.columns],
                    "sample_rows": rows,
                }
            )
        if set(SIMULATION_SHEETS) & set(inspection.sheets):
            try:
                baseline = {}
                for name in ("Products", "Machines", "Products_Stages", "Products_Machines", "Op_Times_Costs", "Op_Capacities"):
                    contract = CONTRACT_BY_TABLE[name]
                    descriptor = descriptors[(contract.sheet_name, name)]
                    data = workbook[contract.sheet_name].iter_rows(min_row=descriptor.cell_range.min_row + 1, max_row=descriptor.cell_range.max_row, min_col=descriptor.cell_range.min_col, max_col=descriptor.cell_range.max_col, values_only=True)
                    baseline[name] = [{col.name: transform_value(row[i], col.logical_type) for i, col in enumerate(contract.columns)} for row in data]
                simulation = read_simulation_data(path, baseline)
                if simulation:
                    issues.append({"severity": "info", "message": f"Se detectaron datos de simulación para {len(simulation['products'])} productos."})
                    for sheet_name, headers in SIMULATION_SHEETS.items():
                        sheet = workbook[sheet_name]
                        raw_rows = [(number, [cell.value for cell in row]) for number, row in enumerate(sheet.iter_rows(min_row=6, max_col=len(headers)), start=6) if any(cell.value is not None for cell in row)]
                        preview_tables.append({
                            "sheet_name": sheet_name, "source_table_name": sheet_name,
                            "physical_target_table": "dataset_records · configuración de simulación",
                            "row_count": len(raw_rows), "range": f"A5:{get_column_letter(len(headers))}{5 + len(raw_rows)}",
                            "columns": [{"name": header, "logical_type": "dato de simulación"} for header in headers],
                            "sample_rows": [{"_source_row": number, **dict(zip(headers, values))} for number, values in raw_rows[:sample_size]],
                        })
            except (SimulationDataError, ValueError, KeyError) as error:
                issues.append({"severity": "fatal", "message": f"Datos de simulación: {error}"})
    finally:
        workbook.close()

    return {
        "sheets": list(inspection.sheets),
        "table_count": len(preview_tables),
        "total_rows": sum(table["row_count"] for table in preview_tables),
        "formula_cell_count": sum(len(cells) for cells in inspection.formula_cells.values()),
        "tables": preview_tables,
        "issues": issues,
        "can_confirm": not any(issue["severity"] == "fatal" for issue in issues),
    }


def _issue(
    session: Session,
    dataset_import: DatasetImport,
    *,
    severity: str,
    rule_code: str,
    message: str,
    block: ImportBlock | None = None,
    source_row: int | None = None,
    source_column: str | None = None,
    raw_value: Any = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        ImportValidationIssue(
            import_id=dataset_import.id,
            block_id=block.id if block else None,
            severity=severity,
            rule_code=rule_code,
            source_row=source_row,
            source_column=source_column,
            raw_value=_as_raw(raw_value),
            message=message,
            details=details or {},
        )
    )


def _has_fatal_issues(session: Session, import_id: UUID) -> bool:
    session.flush()
    return bool(
        session.scalar(
            select(func.count())
            .select_from(ImportValidationIssue)
            .where(ImportValidationIssue.import_id == import_id, ImportValidationIssue.severity == "fatal")
        )
    )


def _prepare_blocks(session: Session, dataset_import: DatasetImport, descriptors: tuple[TableDescriptor, ...]) -> dict[str, ImportBlock]:
    by_name = {(descriptor.sheet_name, descriptor.source_table_name): descriptor for descriptor in descriptors}
    expected = {(contract.sheet_name, contract.source_table_name) for contract in TABLE_CONTRACTS}
    for descriptor in descriptors:
        if (descriptor.sheet_name, descriptor.source_table_name) not in expected:
            _issue(
                session,
                dataset_import,
                severity="warning",
                rule_code="UNRECOGNIZED_TABLE",
                message=f"La tabla {descriptor.source_table_name} no pertenece al contrato activo.",
                details={"sheet": descriptor.sheet_name, "range": descriptor.cell_range.reference},
            )

    blocks: dict[str, ImportBlock] = {}
    for contract in TABLE_CONTRACTS:
        descriptor = by_name.get((contract.sheet_name, contract.source_table_name))
        if descriptor is None:
            _issue(
                session,
                dataset_import,
                severity="fatal",
                rule_code="MISSING_TABLE",
                message=f"Falta la tabla requerida {contract.source_table_name} en la hoja {contract.sheet_name}.",
            )
            continue
        expected_columns = tuple(column.name for column in contract.columns)
        accepted_columns = _accepted_column_sets(contract)
        if descriptor.columns not in accepted_columns:
            _issue(
                session,
                dataset_import,
                severity="fatal",
                rule_code="INVALID_TABLE_COLUMNS",
                message=f"Los encabezados de {contract.source_table_name} no coinciden con el contrato.",
                details={"expected": expected_columns, "accepted": accepted_columns, "actual": descriptor.columns},
            )
        elif descriptor.columns != expected_columns:
            defaults = _default_values(contract)
            _issue(
                session,
                dataset_import,
                severity="warning",
                rule_code="OPTIONAL_COLUMN_DEFAULTED",
                message=f"Falta la columna {', '.join(name for name in expected_columns if name not in descriptor.columns)} en {contract.source_table_name}; se cargará con valores predeterminados.",
                details={"expected": expected_columns, "actual": descriptor.columns, "defaults": defaults},
            )
        if contract.expected_rows is not None and descriptor.cell_range.data_row_count != contract.expected_rows:
            _issue(
                session,
                dataset_import,
                severity="info",
                rule_code="UNEXPECTED_ROW_COUNT",
                message=f"La tabla {contract.source_table_name} tiene una cantidad de filas distinta a la muestra de referencia; se permite el volumen real.",
                details={"expected": contract.expected_rows, "actual": descriptor.cell_range.data_row_count},
            )
        block = ImportBlock(
            import_id=dataset_import.id,
            sheet_name=contract.sheet_name,
            source_table_name=contract.source_table_name,
            source_range=descriptor.cell_range.reference,
            rows_declared=descriptor.cell_range.data_row_count,
            status="validated_structure",
            column_profile={"columns": list(descriptor.columns), "canonical_columns": list(expected_columns), "defaults": _default_values(contract)},
        )
        session.add(block)
        blocks[contract.source_table_name] = block
    session.flush()
    return blocks


def _store_batch(session: Session, rows: list[dict[str, Any]]) -> None:
    if rows:
        session.execute(insert(DatasetRecord), rows)
        rows.clear()


def _validate_references(session: Session, dataset_import: DatasetImport, blocks: dict[str, ImportBlock]) -> None:
    cached_domains: dict[tuple[str, str], set[Any]] = {}

    def domain_values(table_name: str, column: str) -> set[Any]:
        cache_key = (table_name, column)
        if cache_key not in cached_domains:
            values = session.execute(
                select(DatasetRecord.payload).where(
                    DatasetRecord.import_id == dataset_import.id,
                    DatasetRecord.source_table_name == table_name,
                )
            )
            cached_domains[cache_key] = {payload[column] for (payload,) in values if column in payload}
        return cached_domains[cache_key]

    for table_name, column, parent_table, parent_column in REFERENCE_RULES:
        parent_values = domain_values(parent_table, parent_column)
        rows = session.execute(
            select(DatasetRecord.source_row, DatasetRecord.payload).where(
                DatasetRecord.import_id == dataset_import.id,
                DatasetRecord.source_table_name == table_name,
            )
        )
        for source_row, payload in rows:
            if payload[column] not in parent_values:
                _issue(
                    session,
                    dataset_import,
                    severity="fatal",
                    rule_code="UNKNOWN_REFERENCE",
                    message=f"{column} {payload[column]} referencia un valor inexistente en {parent_table}.",
                    block=blocks.get(table_name),
                    source_row=source_row,
                    source_column=column,
                    raw_value=payload[column],
                )


def _validate_periods(session: Session, dataset_import: DatasetImport, blocks: dict[str, ImportBlock]) -> None:
    period_row = session.execute(
        select(DatasetRecord.payload).where(
            DatasetRecord.import_id == dataset_import.id,
            DatasetRecord.source_table_name == "Periods",
        )
    ).scalar_one_or_none()
    if period_row is None:
        return
    period_count = period_row["N_periods"]
    for contract in TABLE_CONTRACTS:
        if "Period" not in {column.name for column in contract.columns}:
            continue
        rows = session.execute(
            select(DatasetRecord.source_row, DatasetRecord.payload).where(
                DatasetRecord.import_id == dataset_import.id,
                DatasetRecord.source_table_name == contract.source_table_name,
            )
        )
        for source_row, payload in rows:
            period = payload["Period"]
            if period < 1 or period > period_count:
                _issue(
                    session,
                    dataset_import,
                    severity="fatal",
                    rule_code="PERIOD_OUT_OF_RANGE",
                    message=f"El periodo debe estar entre 1 y {period_count}.",
                    block=blocks.get(contract.source_table_name),
                    source_row=source_row,
                    source_column="Period",
                    raw_value=period,
                )


def _validate_model_inputs(session: Session, dataset_import: DatasetImport, blocks: dict[str, ImportBlock]) -> None:
    price_rules = (
        ("Sales_Contract_Demands", "Forecast_Contract_Demands", ("Product", "Customer", "Period")),
        ("Sales_NonContract_Demands", "Details_NonContract_Demands", ("Product", "Market", "Period")),
    )
    tables = {"Machines", "Periods", "Op_Capacities"}
    tables.update(name for demand, prices, _ in price_rules for name in (demand, prices))
    records = defaultdict(list)
    for table, row, payload in session.execute(
        select(DatasetRecord.source_table_name, DatasetRecord.source_row, DatasetRecord.payload)
        .where(DatasetRecord.import_id == dataset_import.id, DatasetRecord.source_table_name.in_(tables))
        .order_by(DatasetRecord.source_row)
    ):
        records[table].append((row, payload))

    if records["Periods"]:
        period_count = records["Periods"][0][1]["N_periods"]
        machines = {record["Machine"] for _, record in records["Machines"]}
        available = {
            (record["Machine"], record["Period"])
            for _, record in records["Op_Capacities"]
            if record["Machine"] in machines and record["Period"] <= period_count
        }
        missing_count = len(machines) * period_count - len(available)
        if missing_count:
            missing = (
                f"{machine} (periodo {period})"
                for machine in sorted(machines)
                for period in range(1, period_count + 1)
                if (machine, period) not in available
            )
            examples = ", ".join(islice(missing, 5))
            _issue(
                session, dataset_import, severity="fatal", rule_code="MISSING_MACHINE_CAPACITY",
                message=f"Faltan {missing_count} capacidades por máquina y periodo en Op_Capacities: {examples}.",
                block=blocks.get("Op_Capacities"),
            )

    for demand, prices, fields in price_rules:
        priced_keys = {tuple(record[field] for field in fields) for _, record in records[prices]}
        for row, record in records[demand]:
            key = tuple(record[field] for field in fields)
            if key in priced_keys:
                continue
            missing_key = ", ".join(str(value) for value in key)
            _issue(
                session, dataset_import, severity="fatal", rule_code="MISSING_DEMAND_PRICE",
                message=f"Falta el precio de {missing_key} en {prices} para esta demanda.",
                block=blocks.get(demand), source_row=row,
            )
            # A missing price affects every scenario for this key. Report it once.
            priced_keys.add(key)


def _normalise_probabilities(session: Session, dataset_import: DatasetImport, blocks: dict[str, ImportBlock]) -> None:
    scenarios = list(
        session.scalars(
            select(DatasetRecord).where(
                DatasetRecord.import_id == dataset_import.id,
                DatasetRecord.source_table_name == "Scenarios",
            )
        )
    )
    if not scenarios:
        return
    total = sum((Decimal(record.payload["Probability"]) for record in scenarios), Decimal("0"))
    if total <= 0:
        _issue(
            session,
            dataset_import,
            severity="fatal",
            rule_code="INVALID_PROBABILITY_SUM",
            message="La suma de probabilidades debe ser positiva.",
            block=blocks.get("Scenarios"),
            raw_value=total,
        )
        return
    if abs(total - Decimal("1")) > Decimal("0.05"):
        _issue(
            session,
            dataset_import,
            severity="fatal",
            rule_code="INVALID_PROBABILITY_SUM",
            message="La suma de probabilidades se desvía demasiado de 1 para normalizarla.",
            block=blocks.get("Scenarios"),
            raw_value=total,
        )
        return
    if total != Decimal("1"):
        _issue(
            session,
            dataset_import,
            severity="warning",
            rule_code="PROBABILITY_NORMALIZED",
            message="Las probabilidades se conservaron y se normalizaron para los cálculos.",
            block=blocks.get("Scenarios"),
            raw_value=total,
            details={"original_sum": _decimal_string(total)},
        )
    for record in scenarios:
        payload = dict(record.payload)
        original = Decimal(payload["Probability"])
        payload["Probability_original"] = _decimal_string(original)
        payload["Probability_normalized"] = _decimal_string(original / total)
        record.payload = payload


def _finish_blocks(blocks: dict[str, ImportBlock], stats: dict[str, dict[str, int]]) -> None:
    for table_name, block in blocks.items():
        values = stats[table_name]
        block.rows_extracted = values["extracted"]
        block.rows_valid = values["valid"]
        block.rows_rejected = values["rejected"]
        block.status = "failed" if values["rejected"] else "succeeded"


def process_import(session: Session, import_id: UUID) -> DatasetImport:
    dataset_import = session.get(DatasetImport, import_id)
    if dataset_import is None:
        raise ImportProcessingError("No existe la importación solicitada.")
    if dataset_import.status == "succeeded":
        return dataset_import

    source_path = Path(dataset_import.stored_path)
    if not source_path.is_file():
        raise ImportProcessingError("No se encontró el archivo de origen de la importación.")

    session.execute(delete(DatasetRecord).where(DatasetRecord.import_id == import_id))
    session.execute(delete(ImportValidationIssue).where(ImportValidationIssue.import_id == import_id))
    session.execute(delete(ImportBlock).where(ImportBlock.import_id == import_id))
    dataset_import.status = "running"
    dataset_import.phase = "inspecting"
    dataset_import.progress_rows = 0
    dataset_import.error_code = None
    dataset_import.error_message = None
    dataset_import.started_at = utcnow()
    dataset_import.finished_at = None
    session.flush()

    try:
        inspection = inspect_workbook(source_path)
    except WorkbookInspectionError as error:
        _issue(session, dataset_import, severity="fatal", rule_code="INVALID_WORKBOOK", message=str(error))
        dataset_import.status = "failed"
        dataset_import.phase = "failed"
        dataset_import.error_code = "INVALID_WORKBOOK"
        dataset_import.error_message = str(error)
        dataset_import.finished_at = utcnow()
        session.commit()
        return dataset_import

    blocks = _prepare_blocks(session, dataset_import, inspection.tables)
    previous_import_count = session.scalar(
        select(func.count())
        .select_from(DatasetImport)
        .where(DatasetImport.sha256 == dataset_import.sha256, DatasetImport.id != dataset_import.id)
    )
    if previous_import_count:
        _issue(
            session,
            dataset_import,
            severity="warning",
            rule_code="DUPLICATE_FILE_HASH",
            message="Ya existe una importación previa con el mismo contenido SHA-256.",
            details={"previous_import_count": previous_import_count},
        )
    if _has_fatal_issues(session, import_id):
        dataset_import.status = "failed"
        dataset_import.phase = "failed"
        dataset_import.error_code = "INVALID_STRUCTURE"
        dataset_import.error_message = "La estructura del archivo no cumple el contrato del dataset."
        dataset_import.finished_at = utcnow()
        session.commit()
        return dataset_import

    descriptors = {(descriptor.sheet_name, descriptor.source_table_name): descriptor for descriptor in inspection.tables}
    stats: dict[str, dict[str, int]] = defaultdict(lambda: {"extracted": 0, "valid": 0, "rejected": 0})
    seen_keys: dict[str, set[str]] = defaultdict(set)
    pending: list[dict[str, Any]] = []

    dataset_import.phase = "extracting"
    values_workbook = load_workbook(source_path, read_only=True, data_only=True)
    formulas_workbook = load_workbook(source_path, read_only=True, data_only=False)
    try:
        contracts_by_sheet: dict[str, list[TableContract]] = defaultdict(list)
        for contract in TABLE_CONTRACTS:
            contracts_by_sheet[contract.sheet_name].append(contract)

        for sheet_name, contracts in contracts_by_sheet.items():
            value_sheet = values_workbook[sheet_name]
            formula_sheet = formulas_workbook[sheet_name]
            table_by_row: dict[int, list[tuple[TableContract, TableDescriptor]]] = defaultdict(list)
            max_row = 0
            max_col = 0
            for contract in contracts:
                descriptor = descriptors[(sheet_name, contract.source_table_name)]
                max_row = max(max_row, descriptor.cell_range.max_row)
                max_col = max(max_col, descriptor.cell_range.max_col)
                for row_number in range(descriptor.cell_range.min_row, descriptor.cell_range.max_row + 1):
                    table_by_row[row_number].append((contract, descriptor))

            value_rows = value_sheet.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col)
            formula_rows = formula_sheet.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col)
            for source_row, (value_cells, formula_cells) in enumerate(zip(value_rows, formula_rows), start=1):
                for contract, descriptor in table_by_row.get(source_row, []):
                    block = blocks[contract.source_table_name]
                    start_col = descriptor.cell_range.min_col
                    end_col = descriptor.cell_range.max_col
                    row_values = value_cells[start_col - 1 : end_col]
                    row_formulas = formula_cells[start_col - 1 : end_col]
                    expected_headers = tuple(column.name for column in contract.columns)
                    accepted_headers = _accepted_column_sets(contract)
                    if source_row == descriptor.cell_range.min_row:
                        actual_headers = tuple(str(cell.value).strip() if cell.value is not None else "" for cell in row_values)
                        if actual_headers not in accepted_headers:
                            _issue(
                                session,
                                dataset_import,
                                severity="fatal",
                                rule_code="HEADER_CELL_MISMATCH",
                                message=f"Los encabezados visibles de {contract.source_table_name} no coinciden con el contrato.",
                                block=block,
                                source_row=source_row,
                                details={"expected": expected_headers, "accepted": accepted_headers, "actual": actual_headers},
                            )
                        continue

                    stats[contract.source_table_name]["extracted"] += 1
                    payload: dict[str, str | int] = {}
                    formula_columns: list[str] = []
                    row_has_error = False
                    header_indexes = {name: index for index, name in enumerate(descriptor.columns)}
                    defaults = _default_values(contract)
                    for column_contract in contract.columns:
                        column_index = header_indexes.get(column_contract.name)
                        if column_index is None:
                            raw_value = defaults.get(column_contract.name)
                            value_cell = None
                            formula_cell = None
                        else:
                            value_cell = row_values[column_index]
                            formula_cell = row_formulas[column_index]
                            raw_value = value_cell.value
                        if formula_cell is not None and formula_cell.data_type == "f":
                            formula_columns.append(column_contract.name)
                            if value_cell.value is None:
                                row_has_error = True
                                _issue(
                                    session,
                                    dataset_import,
                                    severity="fatal",
                                    rule_code="FORMULA_WITHOUT_CACHED_VALUE",
                                    message="La fórmula no tiene un valor calculado disponible.",
                                    block=block,
                                    source_row=source_row,
                                    source_column=column_contract.name,
                                )
                        try:
                            payload[column_contract.name] = transform_value(raw_value, column_contract.logical_type)
                        except ValueError as error:
                            row_has_error = True
                            _issue(
                                session,
                                dataset_import,
                                severity="fatal",
                                rule_code="INVALID_VALUE",
                                message=str(error),
                                block=block,
                                source_row=source_row,
                                source_column=column_contract.name,
                                raw_value=raw_value,
                            )
                    if row_has_error:
                        stats[contract.source_table_name]["rejected"] += 1
                        continue

                    natural_key = json.dumps([payload[column] for column in contract.natural_key], ensure_ascii=False, separators=(",", ":"))
                    if natural_key in seen_keys[contract.source_table_name]:
                        stats[contract.source_table_name]["rejected"] += 1
                        _issue(
                            session,
                            dataset_import,
                            severity="fatal",
                            rule_code="DUPLICATE_NATURAL_KEY",
                            message="La combinación que identifica la fila está repetida.",
                            block=block,
                            source_row=source_row,
                            details={"natural_key": natural_key},
                        )
                        continue
                    seen_keys[contract.source_table_name].add(natural_key)
                    if formula_columns:
                        for formula_column in formula_columns:
                            _issue(
                                session,
                                dataset_import,
                                severity="info",
                                rule_code="SOURCE_FORMULA",
                                message="El valor importado proviene de una fórmula con valor calculado almacenado.",
                                block=block,
                                source_row=source_row,
                                source_column=formula_column,
                            )
                    pending.append(
                        {
                            "import_id": dataset_import.id,
                            "source_table_name": contract.source_table_name,
                            "source_row": source_row,
                            "natural_key": natural_key,
                            "payload": payload,
                            "formula_columns": formula_columns,
                        }
                    )
                    stats[contract.source_table_name]["valid"] += 1
                    dataset_import.progress_rows += 1
                    if len(pending) >= settings.import_batch_size:
                        _store_batch(session, pending)
                        session.flush()
        _store_batch(session, pending)
        session.flush()
    finally:
        values_workbook.close()
        formulas_workbook.close()

    dataset_import.phase = "validating"
    _finish_blocks(blocks, stats)
    _validate_references(session, dataset_import, blocks)
    _validate_periods(session, dataset_import, blocks)
    _validate_model_inputs(session, dataset_import, blocks)
    _normalise_probabilities(session, dataset_import, blocks)
    try:
        baseline = {
            name: list(session.scalars(select(DatasetRecord.payload).where(DatasetRecord.import_id == import_id, DatasetRecord.source_table_name == name)))
            for name in ("Products", "Machines", "Products_Stages", "Products_Machines", "Op_Times_Costs", "Op_Capacities")
        }
        simulation = read_simulation_data(source_path, baseline)
        if simulation is not None:
            session.add(DatasetRecord(import_id=import_id, source_table_name="SimulationConfig", source_row=5, natural_key="simulation-v1", payload=simulation, formula_columns=[]))
            _issue(session, dataset_import, severity="info", rule_code="SIMULATION_DATA_IMPORTED", message=f"Se importaron datos de simulación para {len(simulation['products'])} productos.")
    except SimulationDataError as error:
        _issue(session, dataset_import, severity="fatal", rule_code="INVALID_SIMULATION_DATA", message=str(error))
    dataset_import.source_metadata = {
        "sheets": list(inspection.sheets),
        "table_count": len(inspection.tables),
        "uncompressed_size_bytes": inspection.uncompressed_size_bytes,
        "formula_cell_count": sum(len(cells) for cells in inspection.formula_cells.values()),
    }

    if _has_fatal_issues(session, import_id):
        dataset_import.status = "failed"
        dataset_import.phase = "failed"
        dataset_import.error_code = "VALIDATION_FAILED"
        dataset_import.error_message = "La importación contiene errores fatales de calidad."
        dataset_import.finished_at = utcnow()
        session.commit()
        return dataset_import

    dataset_import.phase = "materializing"
    dataset = Dataset(
        source_import_id=dataset_import.id,
        version=CONTRACT_VERSION,
        is_active=not bool(session.scalar(select(func.count()).select_from(Dataset).where(Dataset.is_active.is_(True)))),
    )
    session.add(dataset)
    session.flush()
    normalized_counts = materialize_dataset(session, import_id=dataset_import.id, dataset_id=dataset.id)
    session.execute(
        update(DatasetRecord)
        .where(DatasetRecord.import_id == dataset_import.id)
        .values(dataset_id=dataset.id)
    )
    dataset_import.source_metadata = {
        **dataset_import.source_metadata,
        "normalized_table_counts": normalized_counts,
    }
    dataset_import.status = "succeeded"
    dataset_import.phase = "completed"
    dataset_import.finished_at = utcnow()
    session.commit()
    return dataset_import


def mark_import_failed(session: Session, import_id: UUID, error: Exception) -> None:
    dataset_import = session.get(DatasetImport, import_id)
    if dataset_import is None:
        return
    dataset_import.status = "failed"
    dataset_import.phase = "failed"
    dataset_import.error_code = "UNEXPECTED_IMPORT_ERROR"
    dataset_import.error_message = str(error)[:1_000]
    dataset_import.finished_at = utcnow()
    session.commit()
