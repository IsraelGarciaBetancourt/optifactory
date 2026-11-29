"""Check economic parity and render reports from the disposable validation run.

Requires validation-only pypdf and PyMuPDF, in addition to backend dependencies.
Reads the private local test token only for GETs to the isolated localhost API.
"""
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from openpyxl import load_workbook
from pypdf import PdfReader
import pymupdf

output = Path(sys.argv[1]).resolve()
evidence = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
summary = evidence["summary"]
book = load_workbook(output / "report.xlsx", data_only=True)
values = {row[0]: row[1] for row in book["Resumen"].iter_rows(values_only=True) if len(row) > 1}
for key in ("modeled_margin", "effective_objective_zef", "aggregate_objective_za", "setup_cost", "maintenance_cost"):
    assert abs(float(values[key]) - summary[key]) < 0.011, key
reader = PdfReader(output / "report.pdf")
text = "\n".join(page.extract_text() for page in reader.pages)
assert evidence["run_id"] in text
for key in ("modeled_margin", "effective_objective_zef", "aggregate_objective_za"):
    assert str(summary[key]) in text, key
document = pymupdf.open(output / "report.pdf")
for index, page in enumerate(document):
    page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25)).save(str(output / f"pdf-page-{index + 1}.png"))
token = json.loads((output / "browser-token.json").read_text(encoding="utf-8"))["access_token"]
endpoint = f"http://127.0.0.1:8000/api/v1/production-optimization/runs/{evidence['run_id']}"
with urlopen(Request(endpoint, headers={"Authorization": f"Bearer {token}"})) as response:
    api_run = json.load(response)
assert api_run["id"] == evidence["run_id"]
assert abs(float(api_run["objective_value"]) - summary["effective_objective_zef"]) < 0.011
result = {"run_id": evidence["run_id"], "xlsx_values_match": True, "pdf_values_match": True,
          "pdf_pages_rendered": len(reader.pages), "authenticated_api_matches": True}
(output / "artifact-evidence.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result))
