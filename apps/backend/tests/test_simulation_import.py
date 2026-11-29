from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.etl.service import build_workbook_preview, process_import
from app.etl.simulation_data import SHEETS
from app.models.etl import DatasetImport, DatasetRecord, ImportValidationIssue
from app.schemas.production_resources import ProductionResourcesOverviewResponse
from app.services.production_resources import build_production_resources_overview

SOURCE = Path(__file__).resolve().parents[3] / "Data_Short.xlsx"
ROUTES = {"A": [619,605,338,590,316,527], "B": [619,605,338,590,316,527], "C": [331,605,338,324,316,527], "D": [331,605,616,338,727,324,330,316,527], "E": [761,605,530,590,728]}


def fixture_workbook(path: Path) -> Path:
    workbook = load_workbook(SOURCE, data_only=True)
    def table(sheet, name):
        ws = workbook[sheet]
        values = [[cell.value for cell in row] for row in ws[ws.tables[name].ref]]
        return [dict(zip(values[0], row)) for row in values[1:]]
    source_stages = table("Sets", "Products_Stages")
    source_times = {(row["Product"], row["Machine"]): row["Production time"] for row in table("Operations", "Op_Times_Costs")}
    source_caps = {row["Machine"]: row for row in table("Operations", "Op_Capacities") if row["Period"] == 1}
    sheets = {}
    for name, columns in SHEETS.items():
        ws = workbook.create_sheet(name)
        for col, value in enumerate(columns, 1): ws.cell(5, col, value)
        sheets[name] = ws
    params = [("Tiempo de traslado", 1), ("Disciplina de cola", "FIFO"), ("Máquinas en paralelo", 1), ("Disponibilidad", "Continua"), ("Capacidad de colas", "Sin límite"), ("Tiempo de proceso", "Tiempo por unidad × cantidad"), ("Inicio de llegadas", 0), ("Límite de demostración", 500), ("Velocidad visual", 1), ("Periodo de capacidad", 1)]
    for row in params: sheets["Sim_Parametros"].append(row)
    for product, machine_list in ROUTES.items():
        sheets["Sim_Productos"].append([product, f"Producto {product}", 20, 1, 5, 0, "Sí", "Propuesta"])
        stages = sorted((row for row in source_stages if row["Product"] == product), key=lambda row: row["Order"])
        for stage, machine in zip(stages, machine_list):
            sheets["Sim_Rutas"].append([product, stage["Order"], stage["Stage"], machine, source_times[product, machine], "Sin confirmar", "Operations", "Propuesta"])
        for index in range(len(stages)-1):
            a, b = stages[index:index+2]
            sheets["Sim_Traslados"].append([product, a["Order"], a["Stage"], machine_list[index], b["Order"], b["Stage"], machine_list[index+1], index+1, "Propuesta"])
        sheets["Sim_Consumos"].append([product, "MP", 1, "Sin confirmar", "Propuesta"])
    for index, machine in enumerate(sorted(source_caps)):
        cap = source_caps[machine]
        sheets["Sim_Maquinas"].append([machine, "", "", index * 3, 0, 1, cap["Regular time"], cap["Overtime"], "Propuesta"])
    sheets["Sim_Materiales"].append(["MP", "Material genérico", 1000, "Sin confirmar", "Sin reposición", "Propuesta"])
    workbook.save(path)
    return path


def import_workbook(path: Path):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = Session(engine)
    item = DatasetImport(id=uuid4(), original_filename=path.name, stored_path=str(path), sha256=sha256(path.read_bytes()).hexdigest(), file_size_bytes=path.stat().st_size, status="queued", phase="queued", source_metadata={})
    db.add(item); db.commit()
    return db, process_import(db, item.id)


def test_detects_validates_persists_and_exposes_simulation_data(tmp_path: Path):
    path = fixture_workbook(tmp_path / "input.xlsx")
    preview = build_workbook_preview(path)
    assert preview["can_confirm"]
    assert {item["source_table_name"] for item in preview["tables"] if item["sheet_name"].startswith("Sim_")} == set(SHEETS)
    db, item = import_workbook(path)
    with db:
        assert item.status == "succeeded"
        record = db.scalar(select(DatasetRecord).where(DatasetRecord.source_table_name == "SimulationConfig"))
        assert record.dataset_id is not None
        overview = build_production_resources_overview(db)
        assert overview["summary"]["scenario_count"] == 6
        assert overview["summary"]["min_lot_size"] == 5000
        assert overview["summary"]["max_lot_size"] == 18000
        assert overview["summary"]["initial_inventory"] == 48953
        simulation = ProductionResourcesOverviewResponse.model_validate(overview).simulation
        assert len(simulation["products"]) == 5
        assert len(simulation["machines"]) == 14
        a = next(p for p in simulation["products"] if p["code"] == "A")
        assert a["operations"][0]["machine"] == "619"
        assert a["operations"][1]["transferTime"] == "2"
        assert a["materials"][0]["material"] == "MP"
        assert simulation["materials"][0]["stock"] == "1000"


def test_simulation_route_requires_all_the_machines_used_by_the_optimizer(tmp_path: Path):
    path = fixture_workbook(tmp_path / "duplicated-route.xlsx")
    book = load_workbook(path)
    route = book["Sim_Rutas"]
    route["D6"] = route["D7"].value
    route["E6"] = route["E7"].value
    book.save(path)
    preview = build_workbook_preview(path)
    assert not preview["can_confirm"]
    assert any("debe usar una sola vez cada máquina" in issue["message"] for issue in preview["issues"])
    db, item = import_workbook(path)
    with db:
        assert item.status == "failed"


@pytest.mark.parametrize(("sheet", "cells", "rule"), [
    ("Operations", ["A2", "B2", "C2", "D2"], "MISSING_MACHINE_CAPACITY"),
    ("Sales", ["A2", "B2", "C2", "D2"], "MISSING_DEMAND_PRICE"),
    ("Sales", ["L2", "M2", "N2", "O2", "P2", "Q2"], "MISSING_DEMAND_PRICE"),
])
def test_import_blocks_missing_inputs_required_by_the_optimizer(tmp_path: Path, sheet, cells, rule):
    path = tmp_path / "missing-data.xlsx"
    book = load_workbook(SOURCE, data_only=True)
    for cell in cells:
        book[sheet][cell] = None
    book.save(path)
    db, item = import_workbook(path)
    with db:
        assert item.status == "failed"
        codes = db.scalars(select(ImportValidationIssue.rule_code).where(ImportValidationIssue.import_id == item.id))
        assert rule in codes


@pytest.mark.parametrize("sheet,cell,value", [
    ("Sim_Rutas", "A6", None),
    ("Sim_Rutas", "D6", 999),
    ("Sim_Rutas", "E6", 999),
    ("Sim_Traslados", "H6", 0),
    ("Sim_Maquinas", "F6", 2),
    ("Sim_Consumos", "B6", "NO_EXISTE"),
])
def test_invalid_simulation_data_blocks_preview_and_import(tmp_path: Path, sheet: str, cell: str, value):
    path = fixture_workbook(tmp_path / "invalid.xlsx")
    book = load_workbook(path); book[sheet][cell] = value; book.save(path)
    assert not build_workbook_preview(path)["can_confirm"]
    db, item = import_workbook(path)
    with db:
        assert item.status == "failed"
        assert any(issue.rule_code == "INVALID_SIMULATION_DATA" for issue in item.issues)
        assert item.dataset is None


def test_legacy_workbook_still_imports_without_simulation_data():
    db, item = import_workbook(SOURCE)
    with db:
        assert item.status == "succeeded"
        assert build_production_resources_overview(db)["simulation"] is None


def test_partial_simulation_workbook_is_rejected(tmp_path: Path):
    path = fixture_workbook(tmp_path / "partial.xlsx")
    book = load_workbook(path)
    del book["Sim_Traslados"]
    book.save(path)
    preview = build_workbook_preview(path)
    assert not preview["can_confirm"]
    assert any("Sim_Traslados" in issue["message"] for issue in preview["issues"])


def test_initial_arrival_can_use_global_default(tmp_path: Path):
    path = fixture_workbook(tmp_path / "default.xlsx")
    book = load_workbook(path)
    book["Sim_Productos"]["F6"] = None
    for row in book["Sim_Parametros"].iter_rows(min_row=6):
        if row[0].value == "Inicio de llegadas":
            row[1].value = 7
    book.save(path)
    db, item = import_workbook(path)
    with db:
        assert item.status == "succeeded"
        simulation = build_production_resources_overview(db)["simulation"]
        assert simulation["products"][0]["firstArrival"] == "7"
