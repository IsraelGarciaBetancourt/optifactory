// Replay every persisted month of the disposable full-data validation run.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { FactorySimulation, compareIntegralPlansSimulation } from '../apps/web/app/lib/factory-simulation.ts';

const directory = path.resolve(process.argv[2]);
const evidence = JSON.parse(fs.readFileSync(path.join(directory, 'evidence.json'), 'utf8'));
const fixtures = JSON.parse(fs.readFileSync(path.join(directory, 'visual-fixtures.json'), 'utf8'));
const run = fixtures[`/production-optimization/runs/${evidence.run_id}`];
const checks = [];
const close = (a, b, label) => assert.ok(Math.abs(a - b) <= 0.02, `${label}: ${a} != ${b}`);
for (const after of run.input_snapshot.production_schedule) {
  const before = evidence.principal_comparison.before_reference.monthly_plans.find(m => m.period === after.period);
  const atHorizon = new FactorySimulation(before.schedule.config).advance(after.horizon);
  for (const [product, quantity] of Object.entries(before.completed_production)) {
    close(atHorizon.finishedByProduct[product] ?? 0, quantity, `before ${product}`);
  }
  if (!after.config) {
    assert.equal(run.product_plans.filter(p => p.period === after.period).reduce((sum, p) => sum + Number(p.production), 0), 0);
    assert.equal(after.completion, 0);
    checks.push({ period: after.period, after_finished: 0, saved_sequence_reproduced: true, empty_after: true });
    continue;
  }
  const replay = compareIntegralPlansSimulation(before.schedule.config, after.config, after.horizon, {
    setupRate: Number(run.input_snapshot.model_options.setup_cost_per_lot),
    beforeSetupCost: before.schedule.setup_cost, afterSetupCost: after.setup_cost,
  });
  close(replay.before.finishedWithinHorizon, before.total_production, 'before completed meters');
  close(replay.before.repairCost, before.schedule.repair_cost, 'before repair cost');
  close(replay.after.repairCost, after.repair_cost, 'after repair cost');
  close(replay.after.makespan, after.completion, 'after saved sequence makespan');
  assert.ok(replay.after.completedWithinHorizon);
  checks.push({ period: after.period, before_finished: replay.before.finishedWithinHorizon,
    after_finished: replay.after.finishedWithinHorizon, before_setup: replay.before.setupCost,
    after_setup: replay.after.setupCost, before_repair: replay.before.repairCost,
    after_repair: replay.after.repairCost, saved_sequence_reproduced: true });
}
fs.writeFileSync(path.join(directory, 'replay-evidence.json'), JSON.stringify(checks, null, 2));
console.log(JSON.stringify({ run_id: evidence.run_id, months_verified: checks.length, checks }));
