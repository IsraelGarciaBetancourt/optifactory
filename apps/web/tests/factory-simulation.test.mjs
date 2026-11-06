import test from "node:test";
import assert from "node:assert/strict";
import { FactorySimulation, validateSimulation } from "../app/lib/factory-simulation.ts";

const config = {
  transportTime: 1,
  products: [
    { code: "A", quantity: 3, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 4 }, { stage: 2, machine: "M2", timePerUnit: 2 }] },
    { code: "B", quantity: 1, batchSize: 1, arrivalInterval: 1, operations: [{ stage: 1, machine: "M1", timePerUnit: 3 }] },
  ],
};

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
