from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from posixpath import dirname, join, normpath
from zipfile import BadZipFile, ZipFile, is_zipfile

from defusedxml import ElementTree as ET

from app.etl.contracts.cable_dataset_v1 import TABLE_CONTRACTS

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


class WorkbookInspectionError(ValueError):
    pass


@dataclass(frozen=True)
class CellRange:
    reference: str
    min_row: int
    min_col: int
    max_row: int
    max_col: int

    @property
    def data_row_count(self) -> int:
        return self.max_row - self.min_row


@dataclass(frozen=True)
class TableDescriptor:
    sheet_name: str
    source_table_name: str
    columns: tuple[str, ...]
    cell_range: CellRange


@dataclass(frozen=True)
class WorkbookInspection:
    sheets: tuple[str, ...]
    tables: tuple[TableDescriptor, ...]
    formula_cells: dict[str, set[str]]
    file_size_bytes: int
    uncompressed_size_bytes: int


def _column_to_number(value: str) -> int:
    result = 0
    for character in value:
        result = result * 26 + ord(character) - ord("A") + 1
    return result


def _parse_cell_reference(reference: str) -> tuple[int, int]:
    letters = "".join(character for character in reference if character.isalpha())
    digits = "".join(character for character in reference if character.isdigit())
    if not letters or not digits:
        raise WorkbookInspectionError(f"Referencia de celda inválida: {reference}")
    return int(digits), _column_to_number(letters)


def parse_range(reference: str) -> CellRange:
    try:
        start, end = reference.split(":", maxsplit=1)
    except ValueError as error:
        raise WorkbookInspectionError(f"Rango de tabla inválido: {reference}") from error
    min_row, min_col = _parse_cell_reference(start)
    max_row, max_col = _parse_cell_reference(end)
    if min_row > max_row or min_col > max_col:
        raise WorkbookInspectionError(f"Rango invertido: {reference}")
    return CellRange(reference, min_row, min_col, max_row, max_col)


def _relationship_targets(content: bytes) -> dict[str, str]:
    root = ET.fromstring(content)
    return {relationship.attrib["Id"]: relationship.attrib["Target"] for relationship in root}


def _resolve_part(base: str, target: str) -> str:
    """Resolve both package-root and relative OOXML relationship targets."""
    path = normpath(target.lstrip("/") if target.startswith("/") else join(base, target))
    if path == ".." or path.startswith("../"):
        raise WorkbookInspectionError("La relación del XLSX apunta fuera del archivo.")
    return path


def _formula_cells(workbook: ZipFile, sheet_paths: dict[str, str]) -> dict[str, set[str]]:
    formulas: dict[str, set[str]] = {}
    formula_tag = f"{{{MAIN_NS}}}f"
    cell_tag = f"{{{MAIN_NS}}}c"
    for sheet_name, sheet_path in sheet_paths.items():
        found: set[str] = set()
        with workbook.open(sheet_path) as source:
            for _, element in ET.iterparse(source, events=("end",)):
                if element.tag == cell_tag:
                    if element.find(formula_tag) is not None:
                        found.add(element.attrib["r"])
                    element.clear()
        formulas[sheet_name] = found
    return formulas


def inspect_workbook(path: Path, *, max_uncompressed_bytes: int = 2_000_000_000) -> WorkbookInspection:
    if path.suffix.lower() != ".xlsx" or not is_zipfile(path):
        raise WorkbookInspectionError("El archivo no es un XLSX válido.")

    try:
        with ZipFile(path) as workbook:
            members = workbook.infolist()
            uncompressed_size = sum(member.file_size for member in members)
            compressed_size = sum(member.compress_size for member in members)
            if not members or len(members) > 10_000:
                raise WorkbookInspectionError("El archivo XLSX tiene una estructura ZIP no permitida.")
            if uncompressed_size > max_uncompressed_bytes:
                raise WorkbookInspectionError("El contenido descomprimido supera el límite permitido.")
            if compressed_size and uncompressed_size / compressed_size > 200:
                raise WorkbookInspectionError("La razón de compresión del archivo no es segura.")
            if "xl/workbook.xml" not in workbook.namelist() or "xl/_rels/workbook.xml.rels" not in workbook.namelist():
                raise WorkbookInspectionError("Falta la metadata OOXML requerida.")

            workbook_root = ET.fromstring(workbook.read("xl/workbook.xml"))
            workbook_relationships = _relationship_targets(workbook.read("xl/_rels/workbook.xml.rels"))
            sheet_paths: dict[str, str] = {}
            for sheet in workbook_root.findall(f"{{{MAIN_NS}}}sheets/{{{MAIN_NS}}}sheet"):
                relationship_id = sheet.attrib[f"{{{REL_NS}}}id"]
                target = workbook_relationships.get(relationship_id)
                if target is None:
                    raise WorkbookInspectionError(f"No se encontró relación para la hoja {sheet.attrib['name']}.")
                sheet_paths[sheet.attrib["name"]] = _resolve_part("xl", target)

            descriptors: list[TableDescriptor] = []
            for sheet_name, sheet_path in sheet_paths.items():
                relationships_path = normpath(join(dirname(sheet_path), "_rels", f"{Path(sheet_path).name}.rels"))
                if relationships_path not in workbook.namelist():
                    continue
                relationships = _relationship_targets(workbook.read(relationships_path))
                rel_root = ET.fromstring(workbook.read(relationships_path))
                for relationship in rel_root:
                    if not relationship.attrib["Type"].endswith("/table"):
                        continue
                    target = relationships[relationship.attrib["Id"]]
                    table_path = _resolve_part(dirname(sheet_path), target)
                    table_root = ET.fromstring(workbook.read(table_path))
                    columns = tuple(
                        column.attrib["name"]
                        for column in table_root.findall(f"{{{MAIN_NS}}}tableColumns/{{{MAIN_NS}}}tableColumn")
                    )
                    descriptors.append(
                        TableDescriptor(
                            sheet_name=sheet_name,
                            source_table_name=table_root.attrib["displayName"],
                            columns=columns,
                            cell_range=parse_range(table_root.attrib["ref"]),
                        )
                    )

            expected_sheets = {contract.sheet_name for contract in TABLE_CONTRACTS}
            missing_sheets = expected_sheets - set(sheet_paths)
            if missing_sheets:
                raise WorkbookInspectionError(f"Faltan hojas requeridas: {', '.join(sorted(missing_sheets))}.")

            return WorkbookInspection(
                sheets=tuple(sheet_paths),
                tables=tuple(descriptors),
                formula_cells=_formula_cells(workbook, sheet_paths),
                file_size_bytes=path.stat().st_size,
                uncompressed_size_bytes=uncompressed_size,
            )
    except (BadZipFile, KeyError, ET.ParseError) as error:
        raise WorkbookInspectionError("No se pudo leer la estructura interna del XLSX.") from error
