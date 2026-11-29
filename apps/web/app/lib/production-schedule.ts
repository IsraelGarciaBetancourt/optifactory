import { buildPlanSchedule, FactorySimulation, validateSimulation, type SimulationConfig } from "./factory-simulation.ts";

export type ScheduledMachine = {
  code: string;
  regularCapacity: number;
  overtimeCapacity: number;
  regularRate: number;
  overtimeRate: number;
};

function* productionOrders<T>(products: T[]): Generator<T[]> {
  if (products.length <= 1) {
    yield products;
  } else if (products.length <= 4) {
    for (const [index, first] of products.entries()) {
      for (const tail of productionOrders(products.filter((_, other) => other !== index))) {
        yield [first, ...tail];
      }
    }
  } else {
    yield [...products].reverse();
    for (let index = 0; index < products.length; index++) {
      yield [...products.slice(index), ...products.slice(0, index)];
    }
  }
}

export function scheduleProductionMonth(
  config: SimulationConfig,
  machines: ScheduledMachine[],
  horizon: number,
  setupRate: number,
) {
  if (!config.products.length) return null;
  const { products } = config;
  const expected = products.reduce((total, product) => total + product.quantity, 0);
  let best = null;

  function evaluate(candidate: SimulationConfig) {
    if (validateSimulation(candidate)) return null;
    const simulation = new FactorySimulation(candidate);
    const result = simulation.advance(horizon);
    if (!result.complete || Math.abs(result.finishedQuantity - expected) > 1e-6) return null;

    const busy = new Map<string, number>();
    const changes = new Map<string, number>();
    for (const interval of simulation.getTimeline()) {
      if (interval.kind === "breakdown") continue;
      const duration = interval.end - interval.start;
      busy.set(interval.machine, (busy.get(interval.machine) ?? 0) + duration);
      if (interval.kind === "changeover") changes.set(interval.machine, (changes.get(interval.machine) ?? 0) + duration);
    }

    const usage: Record<string, { regular: number; overtime: number; changeover: number }> = Object.create(null);
    let usageCost = 0;
    for (const machine of machines) {
      const time = busy.get(machine.code) ?? 0;
      if (time > machine.regularCapacity + machine.overtimeCapacity + 1e-6) return null;
      const regular = Math.min(time, machine.regularCapacity);
      const overtime = Math.min(machine.overtimeCapacity, Math.max(0, time - regular));
      usage[machine.code] = { regular, overtime, changeover: changes.get(machine.code) ?? 0 };
      usageCost += regular * machine.regularRate + overtime * machine.overtimeRate;
    }
    const setupCost = result.totalChangeovers * setupRate;
    const repairCost = result.maintenanceCost;
    return {
      config: candidate,
      completion: result.time,
      usage,
      setupCost,
      repairCost,
      breakdowns: result.totalBreakdowns,
      downtime: result.totalDowntime,
      changeovers: result.totalChangeovers,
      cost: usageCost + setupCost + repairCost,
    };
  }

  for (const order of productionOrders(products)) {
    for (const factor of [1, 0.5, 2, 4]) {
      const sized = buildPlanSchedule({
        ...config,
        countInstantChangeovers: setupRate > 0,
        products: order.map((product) => ({ ...product, batchSize: product.batchSize * factor })),
      });
      let release = 0;
      const campaign = sized.products.map((product, index) => {
        const firstArrival = Math.max(release, order[index].firstArrival ?? 0);
        const arrivalInterval = Math.max(config.transportTime, order[index].arrivalInterval);
        release = firstArrival + Math.ceil(product.quantity / product.batchSize) * arrivalInterval;
        return { ...product, firstArrival, arrivalInterval };
      });
      const distributed = sized.products.map((product, index) => ({
        ...product,
        firstArrival: Math.max(product.firstArrival ?? 0, order[index].firstArrival ?? 0),
        arrivalInterval: Math.max(product.arrivalInterval, order[index].arrivalInterval),
      }));
      for (const proposed of [distributed, campaign]) {
        const result = evaluate({ ...sized, products: proposed });
        if (result && (!best || result.cost < best.cost - 1e-7 || (Math.abs(result.cost - best.cost) <= 1e-7 && result.completion < best.completion))) best = result;
      }
    }
  }
  return best;
}

export function evaluateConventionalMonth(
  config: SimulationConfig,
  machines: ScheduledMachine[],
  horizon: number,
  setupRate: number,
) {
  if (!config.products.length) {
    return {
      config: null,
      completion: 0,
      completedWithinHorizon: true,
      finishedWithinHorizon: 0,
      expectedQuantity: 0,
      overrunSeconds: 0,
      usage: {},
      setupCost: 0,
      repairCost: 0,
      breakdowns: 0,
      downtime: 0,
      changeovers: 0,
      cost: 0,
    };
  }
  const expected = config.products.reduce((total, product) => total + product.quantity, 0);
  const sized = buildPlanSchedule({
    ...config,
    countInstantChangeovers: setupRate > 0,
  });
  let release = 0;
  const fifoCampaign = sized.products.map((product, index) => {
    const firstArrival = Math.max(release, config.products[index].firstArrival ?? 0);
    const arrivalInterval = Math.max(config.transportTime, config.products[index].arrivalInterval);
    release = firstArrival + Math.ceil(product.quantity / product.batchSize) * arrivalInterval;
    return { ...product, firstArrival, arrivalInterval };
  });
  const candidate: SimulationConfig = { ...sized, products: fifoCampaign };
  if (validateSimulation(candidate)) return null;

  const simulation = new FactorySimulation(candidate);
  const atHorizon = simulation.advance(horizon);
  const completedWithinHorizon = atHorizon.complete && Math.abs(atHorizon.finishedQuantity - expected) <= 1e-6;
  const finishedWithinHorizon = atHorizon.finishedQuantity;
  const completedByProduct = { ...atHorizon.finishedByProduct };
  const workInProcessByProduct: Record<string, number> = {};
  for (const lot of atHorizon.lots) {
    workInProcessByProduct[lot.product] = (workInProcessByProduct[lot.product] ?? 0) + lot.quantity;
  }
  const releasedByProduct = Object.fromEntries(config.products.map(product => [product.code,
    (completedByProduct[product.code] ?? 0) + (workInProcessByProduct[product.code] ?? 0)]));
  const withinTimeline = simulation.getTimeline().map(item => ({ ...item, end: Math.min(item.end, horizon) }))
    .filter(item => item.start < horizon && item.end > item.start);
  const finalState = atHorizon.complete ? atHorizon : simulation.advance(Math.max(horizon * 12, 3600 * 2400));

  const busy = new Map<string, number>();
  const changes = new Map<string, number>();
  for (const interval of withinTimeline) {
    if (interval.kind === "breakdown") continue;
    const duration = interval.end - interval.start;
    busy.set(interval.machine, (busy.get(interval.machine) ?? 0) + duration);
    if (interval.kind === "changeover") changes.set(interval.machine, (changes.get(interval.machine) ?? 0) + duration);
  }

  const usage: Record<string, { regular: number; overtime: number; changeover: number }> = Object.create(null);
  let usageCost = 0;
  for (const machine of machines) {
    const time = busy.get(machine.code) ?? 0;
    const regular = Math.min(time, machine.regularCapacity);
    const overtime = Math.max(0, time - regular);
    usage[machine.code] = { regular, overtime, changeover: changes.get(machine.code) ?? 0 };
    usageCost += regular * machine.regularRate + overtime * machine.overtimeRate;
  }
  const setupCost = atHorizon.totalChangeovers * setupRate;
  const repairCost = atHorizon.maintenanceCost;
  return {
    config: candidate,
    completion: finalState.time,
    completedWithinHorizon,
    finishedWithinHorizon,
    completedByProduct,
    workInProcessByProduct,
    releasedByProduct,
    lateByProduct: Object.fromEntries(config.products.map(product => [product.code,
      Math.max(0, (finalState.finishedByProduct[product.code] ?? 0) - (completedByProduct[product.code] ?? 0))])),
    expectedQuantity: expected,
    overrunSeconds: Math.max(0, finalState.time - horizon),
    usage,
    setupCost,
    repairCost,
    breakdowns: finalState.totalBreakdowns,
    downtime: finalState.totalDowntime,
    changeovers: finalState.totalChangeovers,
    cost: usageCost + setupCost + repairCost,
  };
}

