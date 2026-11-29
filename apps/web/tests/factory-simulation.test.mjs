import test from "node:test";
import assert from "node:assert/strict";
import { FactorySimulation, validateSimulation } from "../app/lib/factory-simulation.ts";
import { formatHours } from "../app/lib/project-units.ts";
import { summarizeBaseCapacity } from "../app/lib/production-capacity.ts";
import { scheduleProductionMonth } from "../app/lib/production-schedule.ts";
import { evaluateConventionalMonth } from "../app/lib/production-schedule.ts";

test("la referencia separa terminados, WIP, tardíos y costos de la ventana", () => {
  const reference = { transportTime: 1, products: [{ code: "A", quantity: 10, batchSize: 1, arrivalInterval: 1,
    operations: [{ stage: 1, machine: "M", timePerUnit: 2 }] }] };
  const machines = [{ code: "M", regularCapacity: 8, overtimeCapacity: 0, regularRate: 1, overtimeRate: 2 }];
  const result = evaluateConventionalMonth(reference, machines, 8, 0);
  assert.equal(result.completedWithinHorizon, false);
  assert.equal(result.completedByProduct.A, 3);
  assert.equal(result.finishedWithinHorizon, 3);
  assert.equal(result.lateByProduct.A, 7);
  assert.equal(result.releasedByProduct.A, result.completedByProduct.A + result.workInProcessByProduct.A);
  assert.equal(result.usage.M.regular, 7); // clips the operation crossing the deadline
  assert.equal(result.usage.M.overtime, 0);
});

const config = {
  transportTime: 1,
  products: [
    { code: "A", quantity: 3, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 4 }, { stage: 2, machine: "M2", timePerUnit: 2 }] },
    { code: "B", quantity: 1, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 3 }] },
  ],
};

test("la secuencia guardada conserva metros, capacidad y costos al reproducirse", async () => {
  const { comparePresentVsOptimizedSimulation } = await import("../app/lib/factory-simulation.ts");
  const products = [["A", 7500, 60, 42], ["B", 6000, 40, 55]].map(([code, quantity, ...times]) => ({
    code, quantity, arrivalInterval: 300, batchSize: 750,
    operations: times.map((timePerUnit, index) => ({ stage: index + 1, machine: `M${index + 1}`, timePerUnit })),
  }));
  const horizon = 210 * 3600;
  const input = { products, transportTime: 300, changeoverTime: 2 * 3600 };
  const machines = ["M1", "M2"].map(code => ({ code, regularCapacity: 147 * 3600, overtimeCapacity: 63 * 3600, regularRate: 0.01, overtimeRate: 0.02 }));
  const saved = scheduleProductionMonth(input, machines, horizon, 120);
  assert.ok(saved);
  assert.equal(saved.setupCost, 240);
  const replay = comparePresentVsOptimizedSimulation(saved.config, horizon, saved);
  assert.equal(replay.optimized.makespan, saved.completion);
  assert.equal(replay.optimized.estimatedOperationalCost, saved.setupCost);
  assert.equal(new FactorySimulation(saved.config).advance(horizon).finishedQuantity, 13500);
  assert.equal(scheduleProductionMonth(input, machines, 100, 120), null);
});

test("muestra la duración simulada y la ventana mensual en horas", () => {
  assert.equal(formatHours(898180.8), "249.49 h");
  assert.equal(formatHours(529200 + 226800), "210 h");
  assert.equal(formatHours(14400), "4 h");
  assert.equal(formatHours(7200), "2 h");
});

test("la capacidad base sale del primer periodo del archivo activo", () => {
  const first = { period: 1, regular_time: "529200", overtime: "226800" };
  const second = { period: 2, regular_time: "400000", overtime: 0 };
  const x = { machine_code: "X", capacities: [second, first] };
  const y = { machine_code: "Y", capacities: [first] };
  const reference = { periods: [2, 1], machines: [x, y] };
  const uniform = summarizeBaseCapacity(reference);
  assert.equal(uniform.period, 1);
  assert.equal(formatHours(uniform.minTotal), "210 h");
  assert.deepEqual(uniform.uniform, { regular: 529200, overtime: 226800 });
  const different = summarizeBaseCapacity({ ...reference, machines: [x, { ...y, capacities: [{ ...first, overtime: 0 }] }] });
  assert.deepEqual([different.minTotal, different.maxTotal, different.uniform], [529200, 756000, null]);
  assert.equal(summarizeBaseCapacity({ ...reference, machines: [x, { ...y, capacities: [second] }] }), null);
});

test("llegadas, transporte y cola FIFO compartida respetan la ocupación", () => {
  const simulation = new FactorySimulation(config);
  let state = simulation.snapshot();
  assert.equal(state.arrived, 2);
  assert.equal(state.lots.filter((lot) => lot.status === "transport").length, 2);
  state = simulation.advance(2);
  assert.equal(state.arrived, 4);
  assert.equal(state.machines.M1.processing.product, "A");
  assert.equal(state.machines.M1.queue.length, 2);
  assert.equal(state.machines.M1.queue[0].product, "B");
  state = simulation.advance(3);
  assert.equal(state.machines.M1.processing.product, "B");
  assert.equal(state.machines.M1.completed, 1);
  state = simulation.advance(100);
  assert.equal(state.complete, true);
  assert.equal(state.time, 19);
  assert.equal(state.finished, 4);
  assert.equal(state.finishedQuantity, 4);
  assert.equal(state.machines.M1.completed, 4);
  assert.equal(state.machines.M2.completed, 3);
  assert.equal(state.lots.length, 0);
});

test("avances parciales y avance único producen el mismo resultado", () => {
  const partial = new FactorySimulation(config);
  for (let i = 0; i < 100; i++) partial.advance(0.25);
  const single = new FactorySimulation(config).advance(25);
  assert.deepEqual(partial.snapshot(), single);
});

test("el último lote puede ser parcial y se valida la configuración", () => {
  const simulation = new FactorySimulation({ transportTime: 1, products: [{ code: "F", quantity: 2.5, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M", timePerUnit: 1 }] }] });
  const state = simulation.advance(50);
  assert.equal(state.finished, 3);
  assert.equal(state.finishedQuantity, 2.5);
  assert.match(validateSimulation({ transportTime: 1, products: [{ ...config.products[0], quantity: 501 }] }), /500/);
  assert.match(validateSimulation({ transportTime: 1, products: [{ ...config.products[0], operations: [{ stage: 1, machine: "", timePerUnit: 1 }] }] }), /Asigna/);
});

test("llegada diferida, traslado por tramo y falta de material se respetan", () => {
  const simulation = new FactorySimulation({
    transportTime: 1,
    materials: [{ code: "MP", stock: 1.5, unit: "u" }],
    products: [{ code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, firstArrival: 2, materials: [{ material: "MP", perUnit: 1 }], operations: [{ stage: 1, machine: "M1", timePerUnit: 1, transferTime: 4 }, { stage: 2, machine: "M2", timePerUnit: 1 }] }],
  });
  assert.equal(simulation.advance(1).arrived, 0);
  let state = simulation.advance(1);
  assert.equal(state.arrived, 1);
  assert.equal(state.materials.MP, 0.5);
  state = simulation.advance(3);
  assert.equal(state.arrived, 2);
  assert.equal(state.lots.filter((lot) => lot.status === "waiting_material").length, 1);
  assert.equal(state.lots.find((lot) => lot.status === "transport").endsAt, 8);
  state = simulation.advance(100);
  assert.equal(state.finished, 1);
  assert.equal(state.blocked, true);
  assert.equal(state.complete, false);
  assert.equal(state.time, 9);
  assert.equal(state.materials.MP, 0.5);
});

test("ajusta lotes grandes al límite sin modificar cantidades", async () => {
  const { fitInitialBatchSizes } = await import("../app/lib/factory-simulation.ts");
  const items = [{ quantity: 23244, batchSize: 1 }, { quantity: 3000, batchSize: 1 }, { quantity: 19, batchSize: 1 }, { quantity: 1400, batchSize: 1 }];
  const sizes = fitInitialBatchSizes(items, 500);
  assert.ok(items.reduce((total, item, i) => total + Math.ceil(item.quantity / sizes[i]), 0) <= 500);
  assert.deepEqual(fitInitialBatchSizes([{ quantity: 10, batchSize: 2 }], 500), [2]);
});

test("la propuesta de programación conserva cantidades y distribuye llegadas", async () => {
  const { buildPlanSchedule } = await import("../app/lib/factory-simulation.ts");
  const input = { transportTime: 1, products: [{ code: "A", quantity: 23244, batchSize: 1, arrivalInterval: 5, operations: [{ stage: 1, machine: "M", timePerUnit: 2 }] }, { code: "B", quantity: 3000, batchSize: 1, arrivalInterval: 5, operations: [{ stage: 1, machine: "M", timePerUnit: 3 }] }] };
  const result = buildPlanSchedule(input);
  assert.deepEqual(result.products.map((p) => p.quantity), [23244, 3000]);
  assert.ok(result.products.reduce((sum, p) => sum + Math.ceil(p.quantity / p.batchSize), 0) <= 40);
  assert.ok(result.products.every((p) => p.arrivalInterval > 5));
  assert.equal(validateSimulation(result), null);
});

test("comprueba carga y finalización dentro de la ventana del plan", async () => {
  const { checkPlanSchedule } = await import("../app/lib/factory-simulation.ts");
  const candidate = { transportTime: 1, products: [{ code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M", timePerUnit: 2 }] }] };
  const plan = [{ machine_code: "M", regular_capacity: 10, overtime_capacity: 0, regular_used: 4, overtime_used: 0 }];
  assert.equal(checkPlanSchedule(candidate, plan).error, null);
  assert.match(checkPlanSchedule(candidate, [{ ...plan[0], regular_used: 3 }]).error, /no coincide/);
  assert.match(checkPlanSchedule(candidate, [{ ...plan[0], regular_capacity: 4 }]).error, /no termina/);
});

test("la comprobación reconcilia la preparación registrada en M05", async () => {
  const { checkPlanSchedule } = await import("../app/lib/factory-simulation.ts");
  const candidate = { transportTime: 1, products: [{ code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M", timePerUnit: 2 }] }] };
  const plan = [{ machine_code: "M", regular_capacity: 20, overtime_capacity: 0, regular_used: 9, overtime_used: 0 }];
  assert.match(checkPlanSchedule(candidate, plan).error, /no coincide/);
  assert.equal(checkPlanSchedule(candidate, plan, 5).error, null);
  assert.match(checkPlanSchedule(candidate, plan, 4).error, /no coincide/);
});

test("selecciona una secuencia por campañas cuando reduce los cambios sin alterar la producción", async () => {
  const { buildPlanSchedule, comparePresentVsOptimizedSimulation, selectPlanSchedule } = await import("../app/lib/factory-simulation.ts");
  const candidate = {
    transportTime: 1,
    products: ["A", "B"].map((code) => ({
      code, quantity: 2, batchSize: 1, arrivalInterval: 1,
      operations: [{ stage: 1, machine: "M", timePerUnit: 3000 }],
    })),
  };
  const plan = [{ machine_code: "M", regular_capacity: 24000, overtime_capacity: 0, regular_used: 12000, overtime_used: 0 }];
  const previous = comparePresentVsOptimizedSimulation(buildPlanSchedule(candidate), 24000);
  const result = selectPlanSchedule(candidate, plan, 0);
  assert.equal("error" in result, false);
  assert.equal(result.validation.strategy, "por campañas");
  assert.ok(result.comparison.optimized.makespan < previous.optimized.makespan);
  assert.equal(result.comparison.optimized.changeovers, 1);
  assert.deepEqual(result.comparison.presentConfig.products, result.comparison.optimizedConfig.products);
  const snapshot = new FactorySimulation(result.comparison.optimizedConfig).advance(result.validation.horizon);
  assert.equal(snapshot.finishedQuantity, 4);
});

test("rechaza capacidad excedida y máquinas duplicadas", async () => {
  const { checkPlanSchedule } = await import("../app/lib/factory-simulation.ts");
  const candidate = { transportTime: 1, products: [{ code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M", timePerUnit: 2 }] }] };
  const row = { machine_code: "M", regular_capacity: 3, overtime_capacity: 5, regular_used: 4, overtime_used: 0 };
  assert.match(checkPlanSchedule(candidate, [row]).error, /capacidad/);
  const valid = { ...row, regular_capacity: 10 };
  assert.match(checkPlanSchedule(candidate, [valid, valid]).error, /más de una vez/);
});

test("conserva traslados aunque ocurran entre actualizaciones de pantalla", () => {
  const sim = new FactorySimulation({ transportTime: 1, products: [{ code: "A", quantity: 1, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 1 }, { stage: 2, machine: "M2", timePerUnit: 1 }] }] });
  const initial = sim.drainTransfers();
  assert.equal(initial.length, 1);
  assert.equal(initial[0].from, "__entrada__");
  const result = sim.advance(100);
  assert.equal(result.complete, true);
  const movements = sim.drainTransfers();
  assert.equal(movements.length, 1);
  assert.equal(movements[0].from, "M1");
  assert.equal(movements[0].machine, "M2");
  assert.deepEqual(sim.drainTransfers(), []);
});

test("simula cambios de formato, fallas de mantenimiento, durabilidad y comparativo Antes vs Ahora", async () => {
  const { comparePresentVsOptimizedSimulation } = await import("../app/lib/factory-simulation.ts");
  const baseWithChangeover = {
    transportTime: 1,
    changeoverTime: 2,
    maintenanceProfile: { mode: "corrective", breakdownInterval: 3, repairDuration: 2, repairCost: 500, preventiveCost: 0 },
    products: [
      { code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
      { code: "B", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
    ],
  };
  const partial = new FactorySimulation(baseWithChangeover);
  for (let i = 0; i < 120; i++) partial.advance(0.25);
  const single = new FactorySimulation(baseWithChangeover).advance(30);
  assert.deepEqual(partial.snapshot(), single);
  assert.equal(single.complete, true);
  assert.ok(single.totalChangeovers >= 1);
  assert.ok(single.totalChangeoverTime >= 2);
  assert.ok(single.totalBreakdowns >= 1);
  assert.ok(single.totalDowntime >= 2);
  assert.ok(single.avgDurabilityPct < 100);

  const report = comparePresentVsOptimizedSimulation(config);
  assert.ok(report.present.makespan >= report.optimized.makespan);
  assert.ok(report.present.breakdowns >= report.optimized.breakdowns);
  assert.ok(report.optimized.avgDurabilityPct >= report.present.avgDurabilityPct);
});

test("proposeStageAssignments empareja cuando coinciden conteos y vacía si difieren", async () => {
  const { proposeStageAssignments } = await import("../app/lib/factory-simulation.ts");
  const route = [
    { stage: 1, sequence_order: 1 },
    { stage: 5, sequence_order: 2 },
  ];
  const sameCount = [
    { machine_code: "527", production_time: 2 },
    { machine_code: "316", production_time: 4 },
    { machine_code: "999", production_time: 0 },
  ];
  assert.deepEqual(proposeStageAssignments(route, sameCount), {
    "1:1": "316",
    "2:5": "527",
  });
  const mismatched = [{ machine_code: "316", production_time: 4 }];
  assert.deepEqual(proposeStageAssignments(route, mismatched), {});
});

test("timeline sin solapamientos por máquina, suma exacta y KPIs en [0, 1]", async () => {
  const { computeSimulationKpis } = await import("../app/lib/factory-simulation.ts");
  const sim = new FactorySimulation({
    transportTime: 1,
    changeoverTime: 2,
    maintenanceProfile: { mode: "corrective", breakdownInterval: 5, repairDuration: 2, repairCost: 680, preventiveCost: 0 },
    products: [
      { code: "A", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 3 }] },
      { code: "B", quantity: 2, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 4 }] },
    ],
  });
  const snap = sim.advance(200);
  assert.equal(snap.complete, true);
  const timeline = sim.getTimeline().filter((item) => item.machine === "M1").sort((a, b) => a.start - b.start);
  for (let i = 1; i < timeline.length; i++) {
    assert.ok(timeline[i].start + 1e-9 >= timeline[i - 1].end, `Solapamiento en M1: ${timeline[i - 1].end} > ${timeline[i].start}`);
  }
  const procSum = timeline.filter((i) => i.kind === "processing").reduce((s, i) => s + (i.end - i.start), 0);
  assert.equal(procSum, 2 * 3 + 2 * 4);

  const kpis = computeSimulationKpis(timeline, sim.getLeadTimes(), snap.time, snap.finishedQuantity);
  assert.equal(kpis.perMachine.length, 1);
  assert.ok(kpis.perMachine[0].utilization >= 0 && kpis.perMachine[0].utilization <= 1);
  assert.ok(kpis.perMachine[0].availability >= 0 && kpis.perMachine[0].availability <= 1);
});

test("comparación integral 3D separa planes distintos, horizonte vs. makespan y deltas con signo", async () => {
  const { compareIntegralPlansSimulation, compareIsolatedPolicySimulation } = await import("../app/lib/factory-simulation.ts");
  const beforeConfig = {
    transportTime: 1,
    changeoverTime: 4,
    products: [
      { code: "A", quantity: 10, batchSize: 5, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
      { code: "B", quantity: 10, batchSize: 5, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
    ],
  };
  const afterConfig = {
    transportTime: 1,
    changeoverTime: 4,
    products: [
      { code: "A", quantity: 15, batchSize: 5, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
      { code: "B", quantity: 12, batchSize: 6, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] },
    ],
  };
  const integral = compareIntegralPlansSimulation(beforeConfig, afterConfig, 56, { setupRate: 120 });
  assert.equal(integral.samePlan, false);
  assert.equal(integral.before.completedWithinHorizon, true);
  assert.equal(integral.after.completedWithinHorizon, false);
  assert.ok(integral.after.overrunSeconds > 0);
  assert.ok(integral.delta.makespan > 0);

  const isolated = compareIsolatedPolicySimulation(
    afterConfig,
    100,
    { label: "Correctivo + 4s", maintenanceMode: "corrective", changeoverTime: 4 },
    { label: "Predictivo + 2s", maintenanceMode: "predictive", changeoverTime: 2 },
    120,
  );
  assert.deepEqual(isolated.baseline.config.products, isolated.alternative.config.products);
  assert.ok(isolated.alternative.metrics.makespan <= isolated.baseline.metrics.makespan);
});

test("el 3D y el evaluador económico reconocen setup y reparaciones solo hasta el cierre", async () => {
  const { compareIntegralPlansSimulation } = await import("../app/lib/factory-simulation.ts");
  const { evaluateConventionalMonth } = await import("../app/lib/production-schedule.ts");
  const config = {
    transportTime: 1, changeoverTime: 2,
    maintenanceProfile: { mode: "corrective", breakdownInterval: 4, repairDuration: 3, repairCost: 7 },
    products: [{ code: "A", quantity: 10, batchSize: 1, arrivalInterval: 1,
      operations: [{ stage: 1, machine: "M1", timePerUnit: 2 }] }],
  };
  const horizon = 8;
  const machines = [{ code: "M1", regularCapacity: 8, overtimeCapacity: 0, regularRate: 1, overtimeRate: 2 }];
  const evaluated = evaluateConventionalMonth(config, machines, horizon, 120);
  const report = compareIntegralPlansSimulation(evaluated.config, evaluated.config, horizon, { setupRate: 120 });
  assert.equal(report.before.finishedWithinHorizon, evaluated.finishedWithinHorizon);
  assert.equal(report.before.setupCost, evaluated.setupCost);
  assert.equal(report.before.repairCost, evaluated.repairCost);
  assert.equal(report.before.operationalSubtotal, evaluated.setupCost + evaluated.repairCost);
  const eventual = new FactorySimulation(config).advance(10000);
  assert.ok(eventual.maintenanceCost > report.before.repairCost);
  assert.ok(report.beforeKpis.perMachine.every(m => m.utilization <= 1 && m.availability >= 0));
});
