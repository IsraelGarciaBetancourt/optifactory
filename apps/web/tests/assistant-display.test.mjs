import test from "node:test";
import assert from "node:assert/strict";
import { columnLabel, displayValue, evidenceSummary } from "../app/lib/assistant-display.ts";

const item = { source: "optimization_machine_plans", scope: "optimización seleccionada", rows: [{ machine_code: "00316", valor: "48.9825120625" }], aggregation: { operation: "avg", column: "utilization_pct" }, order_by: "valor", direction: "desc" };

test("formats values without altering identifiers and explains the verified ranking", () => {
  assert.equal(displayValue("00316", "machine_code"), "00316");
  assert.equal(displayValue("48.9825120625", "valor", item), "48.98 %");
  assert.equal(columnLabel("valor", item), "Promedio · Utilización");
  assert.match(evidenceSummary(item), /máquina 00316.*48\.98 %/);
  assert.match(evidenceSummary(item), /promedio aritmético/);
});

test("does not invent rankings when no ordering or evidence exists", () => {
  assert.equal(evidenceSummary({ ...item, order_by: null }), null);
  assert.equal(evidenceSummary({ ...item, rows: [] }), null);
});
