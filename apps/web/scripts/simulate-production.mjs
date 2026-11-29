import { readFileSync } from "node:fs";
import { scheduleProductionMonth } from "../app/lib/production-schedule.ts";

const { months, setupRate } = JSON.parse(readFileSync(0, "utf8"));
const results = months.map(({ period, config, machines, horizon }) => ({
  period,
  horizon,
  ...(config.products.length
    ? scheduleProductionMonth(config, machines, horizon, setupRate) ?? { failed: true }
    : { config: null, completion: 0, usage: {}, setupCost: 0, repairCost: 0, cost: 0 }),
}));
process.stdout.write(JSON.stringify(results));
