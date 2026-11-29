import { readFileSync } from "node:fs";
import { evaluateConventionalMonth, scheduleProductionMonth } from "../app/lib/production-schedule.ts";

const { months, setupRate, mode = "optimize" } = JSON.parse(readFileSync(0, "utf8"));
const results = months.map(({ period, config, machines, horizon }) => {
  if (mode === "conventional") {
    return {
      period,
      horizon,
      ...(evaluateConventionalMonth(config, machines, horizon, setupRate) ?? { failed: true }),
    };
  }
  return {
    period,
    horizon,
    ...(config.products.length
      ? scheduleProductionMonth(config, machines, horizon, setupRate) ?? { failed: true }
      : { config: null, completion: 0, usage: {}, setupCost: 0, repairCost: 0, breakdowns: 0, downtime: 0, changeovers: 0, cost: 0 }),
  };
});
process.stdout.write(JSON.stringify(results));

