import {
  CHANGEOVER_TIME_IMPROVED,
  CHANGEOVER_TIME_PRESENT,
  MAINTENANCE_PROFILES,
  SETUP_COST_PER_LOT,
} from "./operational-assumptions.ts";

/** Simulación determinista de lotes con colas FIFO, cambios de formato (changeover) y mantenimiento/durabilidad. */
export type SimulationOperation = { stage: number; machine: string; timePerUnit: number; transferTime?: number };
export type SimulationProduct = { code: string; quantity: number; batchSize: number; arrivalInterval: number; firstArrival?: number; operations: SimulationOperation[]; materials?: Array<{ material: string; perUnit: number }> };
export type MaintenanceProfile = {
  mode: "none" | "corrective" | "preventive" | "predictive";
  breakdownInterval?: number;
  repairDuration?: number;
  repairCost?: number;
  preventiveCost?: number;
};
export type SimulationConfig = {
  products: SimulationProduct[];
  transportTime: number;
  maxLots?: number;
  materials?: Array<{ code: string; stock: number; unit: string }>;
  changeoverTime?: number;
  countInstantChangeovers?: boolean;
  maintenanceProfile?: MaintenanceProfile;
};
export type LotState = {
  id: number; product: string; quantity: number; stage: number;
  status: "waiting" | "processing" | "transport" | "waiting_material";
  machine: string; from?: string; startedAt: number; endsAt: number;
};
export type MachineState = {
  code: string;
  processing: LotState | null;
  queue: LotState[];
  completed: number;
  lastProduct?: string;
  changeoverCount: number;
  totalChangeoverTime: number;
  breakdowns: number;
  downtimeTotal: number;
  durabilityPct: number;
  state: "idle" | "processing" | "changeover" | "breakdown";
};
export type SimulationSnapshot = {
  time: number;
  machines: Record<string, MachineState>;
  lots: LotState[];
  materials: Record<string, number>;
  arrived: number;
  finished: number;
  finishedQuantity: number;
  finishedByProduct: Record<string, number>;
  complete: boolean;
  blocked: boolean;
  totalChangeovers: number;
  totalChangeoverTime: number;
  totalBreakdowns: number;
  totalDowntime: number;
  maintenanceCost: number;
  avgDurabilityPct: number;
};
export type TransferEvent = { id: number; product: string; from: string; machine: string; startedAt: number };
export type SimulationInterval = {
  machine: string;
  kind: "processing" | "changeover" | "breakdown";
  start: number;
  end: number;
  product?: string;
  lotId?: number;
};
export type MachineSimulationKpi = {
  machine: string;
  processingTime: number;
  changeoverTime: number;
  breakdownTime: number;
  utilization: number;
  availability: number;
};
export type SimulationKpiReport = {
  perMachine: MachineSimulationKpi[];
  bottleneck: MachineSimulationKpi | null;
  throughput: number;
  avgLeadTime: number;
};
type Event = {
  time: number;
  seq: number;
  type: "arrival" | "finish" | "transfer" | "changeover_done" | "repair_done";
  product?: number;
  lot?: LotState;
  machineCode?: string;
};

/**
 * Empareja automáticamente etapas ordenadas por sequence_order con máquinas factibles ordenadas numéricamente,
 * solo cuando ambos conteos coinciden 1:1 (caso Data_Short.xlsx sin hojas Sim_*).
 */
export function proposeStageAssignments(
  route: Array<{ stage: number; sequence_order: number }>,
  machines: Array<{ machine_code: string; production_time: number | string | null }>,
): Record<string, string> {
  const orderedStages = [...route].sort((a, b) => (a.sequence_order - b.sequence_order) || (a.stage - b.stage));
  const feasibleMachines = machines
    .filter((m) => m.production_time !== null && Number(m.production_time) > 0)
    .sort((a, b) => a.machine_code.localeCompare(b.machine_code, undefined, { numeric: true }));
  if (!orderedStages.length || orderedStages.length !== feasibleMachines.length) {
    return {};
  }
  return Object.fromEntries(
    orderedStages.map((stage, index) => [`${stage.sequence_order}:${stage.stage}`, feasibleMachines[index].machine_code]),
  );
}

/** Genera una propuesta de lotes y llegadas a partir de la carga del plan. */
export function buildPlanSchedule(config: SimulationConfig): SimulationConfig {
  const count = config.products.length;
  if (!count) return config;
  const limit = Math.min(config.maxLots ?? 500, 40);
  const perProduct = Math.max(1, Math.floor(limit / count));
  const products = config.products.map((product) => ({ ...product, batchSize: Math.max(product.batchSize, Math.ceil(product.quantity / perProduct)) }));
  const loads = new Map<string, number>();
  for (const product of products) for (const operation of product.operations) {
    loads.set(operation.machine, (loads.get(operation.machine) ?? 0) + product.quantity * operation.timePerUnit);
  }
  const horizon = Math.max(config.transportTime, ...loads.values());
  return { ...config, products: products.map((product, index) => {
    const batches = Math.ceil(product.quantity / product.batchSize);
    const interval = Math.max(config.transportTime, horizon / Math.max(1, batches));
    return { ...product, arrivalInterval: interval, firstArrival: interval * index / count };
  }) };
}

type MonthlyMachinePlan = Array<{
  machine_code: string;
  regular_capacity: number | string;
  overtime_capacity: number | string;
  regular_used: number | string;
  overtime_used: number | string;
}>;

export function checkPlanSchedule(config: SimulationConfig, plan: MonthlyMachinePlan, plannedSetupTime = 0): { error: string | null; horizon: number; completion: number | null } {
  if (!Number.isFinite(plannedSetupTime) || plannedSetupTime < 0) {
    return { error: "El tiempo de preparación registrado en el plan no es válido.", horizon: 0, completion: null };
  }
  const loads = new Map<string, number>();
  for (const product of config.products) {
    const productLoads = new Map<string, number>();
    for (const operation of product.operations) {
      productLoads.set(operation.machine, (productLoads.get(operation.machine) ?? 0) + product.quantity * operation.timePerUnit);
    }
    for (const [machine, processingTime] of productLoads) {
      // M05 reserves one preparation per active product and machine in the month.
      loads.set(machine, (loads.get(machine) ?? 0) + processingTime + plannedSetupTime);
    }
  }
  const seenMachines = new Set<string>();
  for (const row of plan) {
    if (seenMachines.has(row.machine_code)) return { error: `La máquina ${row.machine_code} aparece más de una vez en el plan.`, horizon: 0, completion: null };
    seenMachines.add(row.machine_code);
    const regular = Number(row.regular_used), overtime = Number(row.overtime_used);
    const regularCapacity = Number(row.regular_capacity), overtimeCapacity = Number(row.overtime_capacity);
    if (![regular, overtime, regularCapacity, overtimeCapacity].every((value) => Number.isFinite(value) && value >= 0) || regular > regularCapacity + 0.01 || overtime > overtimeCapacity + 0.01) return { error: `La capacidad o el uso de la máquina ${row.machine_code} no es válido en el plan.`, horizon: 0, completion: null };
    const expected = regular + overtime;
    const actual = loads.get(row.machine_code) ?? 0;
    if (!Number.isFinite(expected) || !Number.isFinite(actual) || Math.abs(expected - actual) > Math.max(0.01, Math.abs(expected) * 1e-6)) return { error: `La carga de la máquina ${row.machine_code} no coincide con el plan del módulo 05. Revisa cantidades y rutas.`, horizon: 0, completion: null };
    loads.delete(row.machine_code);
  }
  if ([...loads.values()].some((load) => load > 1e-6)) return { error: "La ruta incluye una máquina que no está en el plan seleccionado.", horizon: 0, completion: null };
  const used = plan.filter((row) => Number(row.regular_used) + Number(row.overtime_used) > 1e-6);
  if (!used.length) return { error: "El plan no tiene carga de máquinas para este periodo.", horizon: 0, completion: null };
  const horizon = Math.min(...used.map((row) => Number(row.regular_capacity) + Number(row.overtime_capacity)));
  if (!Number.isFinite(horizon) || horizon <= 0) return { error: "No hay capacidad válida para comprobar el periodo.", horizon: 0, completion: null };
  const result = new FactorySimulation(config).advance(horizon);
  if (!result.complete) return { error: "Esta secuencia no termina dentro de la ventana supuesta del periodo. Revisa las rutas y el plan; no se ha demostrado que el plan sea imposible.", horizon, completion: null };
  return { error: null, horizon, completion: result.time };
}

export type PlanScheduleValidation = {
  horizon: number;
  completion: number;
  strategy: "distribuida" | "por campañas" | "guardada";
};

export function selectPlanSchedule(
  config: SimulationConfig,
  plan: MonthlyMachinePlan,
  plannedSetupTime: number,
): { error: string } | { config: SimulationConfig; validation: PlanScheduleValidation; comparison: PresentVsOptimizedSimulationReport } {
  const staggered = buildPlanSchedule(config);
  const issue = validateSimulation(staggered);
  if (issue) return { error: issue };

  let releaseTime = 0;
  const campaignProducts = staggered.products.map((product) => {
    const firstArrival = releaseTime;
    const batches = Math.ceil(product.quantity / product.batchSize);
    releaseTime += Math.max(
      product.quantity * product.operations[0].timePerUnit,
      batches * staggered.transportTime,
    );
    return { ...product, firstArrival, arrivalInterval: staggered.transportTime };
  });
  const candidates = [
    { strategy: "distribuida", config: staggered },
    { strategy: "por campañas", config: { ...staggered, products: campaignProducts } },
  ] as const;

  let error = "";
  let best: { config: SimulationConfig; validation: PlanScheduleValidation; comparison: PresentVsOptimizedSimulationReport } | undefined;
  for (const candidate of candidates) {
    const checked = checkPlanSchedule(candidate.config, plan, plannedSetupTime);
    if (checked.error || checked.completion === null) {
      error ||= checked.error ?? "No se pudo comprobar la secuencia.";
      continue;
    }
    const comparison = comparePresentVsOptimizedSimulation(candidate.config, checked.horizon);
    if (!best || comparison.optimized.makespan < best.comparison.optimized.makespan) {
      best = {
        config: candidate.config,
        validation: { horizon: checked.horizon, completion: checked.completion, strategy: candidate.strategy },
        comparison,
      };
    }
  }
  return best ?? { error };
}

/** Ajusta los tamaños iniciales solo si el plan excede el límite de lotes. */
export function fitInitialBatchSizes(items: Array<{ quantity: number; batchSize: number }>, maxLots: number): number[] {
  const total = items.reduce((sum, item) => sum + Math.ceil(item.quantity / item.batchSize), 0);
  if (total <= maxLots || items.length > maxLots || items.length === 0) return items.map((item) => item.batchSize);
  const perProduct = Math.floor(maxLots / items.length);
  return items.map((item) => Math.max(item.batchSize, Math.ceil(item.quantity / perProduct)));
}

export function validateSimulation(config: SimulationConfig): string | null {
  if (!config.products.length) return "Selecciona al menos un producto.";
  if (!Number.isFinite(config.transportTime) || config.transportTime <= 0) return "El tiempo de traslado debe ser mayor que cero.";
  if (config.changeoverTime !== undefined && (!Number.isFinite(config.changeoverTime) || config.changeoverTime < 0)) return "El tiempo de cambio debe ser mayor o igual a cero.";
  if (config.maxLots !== undefined && (!Number.isInteger(config.maxLots) || config.maxLots < 1 || config.maxLots > 500)) return "El límite de lotes debe estar entre 1 y 500.";
  const materials = new Set<string>();
  for (const material of config.materials ?? []) {
    if (!material.code || materials.has(material.code) || !Number.isFinite(material.stock) || material.stock < 0) return "Revisa los materiales y sus existencias iniciales.";
    materials.add(material.code);
  }
  const productCodes = new Set<string>();
  let batches = 0;
  for (const p of config.products) {
    if (!p.code || productCodes.has(p.code)) return "Cada producto debe tener un código único.";
    productCodes.add(p.code);
    if (!Number.isFinite(p.quantity) || p.quantity <= 0 || !Number.isFinite(p.batchSize) || p.batchSize <= 0 || !Number.isFinite(p.arrivalInterval) || p.arrivalInterval <= 0) return `Revisa cantidad, tamaño de lote e intervalo de ${p.code}: deben ser mayores que cero.`;
    if (p.firstArrival !== undefined && (!Number.isFinite(p.firstArrival) || p.firstArrival < 0)) return `Revisa la primera llegada de ${p.code}.`;
    if (!p.operations.length || p.operations.some((op) => !op.machine || !Number.isFinite(op.timePerUnit) || op.timePerUnit <= 0 || !Number.isFinite(op.timePerUnit * Math.min(p.quantity, p.batchSize)) || (op.transferTime !== undefined && (!Number.isFinite(op.transferTime) || op.transferTime <= 0)))) return `Asigna a cada etapa de ${p.code} una máquina con tiempo de proceso y traslado positivos.`;
    if ((p.materials ?? []).some((m) => !materials.has(m.material) || !Number.isFinite(m.perUnit) || m.perUnit <= 0)) return `Revisa los materiales de ${p.code}.`;
    batches += Math.ceil(p.quantity / p.batchSize);
  }
  if (batches > (config.maxLots ?? 500)) return `La simulación admite hasta ${config.maxLots ?? 500} lotes. Aumenta el tamaño de lote o reduce la cantidad.`;
  return null;
}

export class FactorySimulation {
  readonly config: SimulationConfig;
  private time = 0;
  private seq = 0;
  private nextLot = 0;
  private arrived = 0;
  private finished = 0;
  private finishedQuantity = 0;
  private finishedByProduct: Record<string, number> = {};
  private events: Event[] = [];
  private visualTransfers: TransferEvent[] = [];
  private machines: Record<string, MachineState> = {};
  private lots = new Map<number, LotState>();
  private materials: Record<string, number> = {};
  private introduced: number[];
  private totalChangeovers = 0;
  private totalChangeoverTime = 0;
  private totalBreakdowns = 0;
  private totalDowntime = 0;
  private maintenanceCost = 0;
  private machineWorkAccum: Record<string, number> = {};
  private machineNextBreakdownAt: Record<string, number> = {};
  private timeline: SimulationInterval[] = [];
  private lotEnteredAt: Record<number, number> = {};
  private leadTimes: number[] = [];

  constructor(config: SimulationConfig) {
    const error = validateSimulation(config);
    if (error) throw new Error(error);
    this.config = config;
    const mp = config.maintenanceProfile;
    this.maintenanceCost = mp && mp.mode !== "none" ? (mp.preventiveCost ?? 0) : 0;
    for (const material of config.materials ?? []) this.materials[material.code] = material.stock;
    this.introduced = config.products.map(() => 0);
    config.products.forEach((product, index) => {
      product.operations.forEach((op) => {
        if (!this.machines[op.machine]) {
          this.machines[op.machine] = {
            code: op.machine,
            processing: null,
            queue: [],
            completed: 0,
            lastProduct: undefined,
            changeoverCount: 0,
            totalChangeoverTime: 0,
            breakdowns: 0,
            downtimeTotal: 0,
            durabilityPct: 100,
            state: "idle",
          };
          this.machineWorkAccum[op.machine] = 0;
          if (mp && mp.mode !== "none" && mp.breakdownInterval && mp.breakdownInterval > 0) {
            this.machineNextBreakdownAt[op.machine] = mp.breakdownInterval;
          }
        }
      });
      this.schedule({ time: product.firstArrival ?? 0, type: "arrival", product: index });
    });
    this.advance(0);
  }
  drainTransfers(): TransferEvent[] { return this.visualTransfers.splice(0); }
  getTimeline(): SimulationInterval[] { return this.timeline.map((item) => ({ ...item })); }
  getLeadTimes(): number[] { return [...this.leadTimes]; }
  private schedule(event: Omit<Event, "seq">) { this.events.push({ ...event, seq: this.seq++ }); }
  private startNext(machine: MachineState, at: number) {
    if (machine.processing || !machine.queue.length || machine.state === "breakdown" || machine.state === "changeover") return;
    const nextLot = machine.queue[0];
    const coTime = this.config.changeoverTime ?? 0;
    if ((coTime > 0 || this.config.countInstantChangeovers) && machine.lastProduct !== undefined && machine.lastProduct !== nextLot.product) {
      machine.changeoverCount++;
      machine.totalChangeoverTime += coTime;
      this.totalChangeovers++;
      this.totalChangeoverTime += coTime;
      if (coTime > 0) {
        machine.state = "changeover";
        machine.lastProduct = nextLot.product;
        this.timeline.push({ machine: machine.code, kind: "changeover", start: at, end: at + coTime, product: nextLot.product });
        this.schedule({ time: at + coTime, type: "changeover_done", machineCode: machine.code });
        return;
      }
    }
    const lot = machine.queue.shift()!;
    const product = this.config.products.find((p) => p.code === lot.product)!;
    const duration = product.operations[lot.stage].timePerUnit * lot.quantity;
    lot.status = "processing"; lot.startedAt = at; lot.endsAt = at + duration;
    machine.processing = lot;
    machine.state = "processing";
    machine.lastProduct = lot.product;
    this.timeline.push({ machine: machine.code, kind: "processing", start: at, end: lot.endsAt, product: lot.product, lotId: lot.id });
    this.schedule({ time: lot.endsAt, type: "finish", lot });
  }
  private enqueue(lot: LotState, machineCode: string, at: number) {
    lot.machine = machineCode; lot.status = "waiting"; lot.from = undefined; lot.startedAt = at; lot.endsAt = at;
    const machine = this.machines[machineCode];
    machine.queue.push(lot);
    this.startNext(machine, at);
  }
  advance(delta: number): SimulationSnapshot {
    if (!Number.isFinite(delta) || delta < 0) throw new Error("Avance de tiempo inválido.");
    const target = this.time + delta;
    while (this.events.length) {
      this.events.sort((a, b) => a.time - b.time || a.seq - b.seq);
      if (this.events[0].time > target) break;
      const event = this.events.shift()!;
      this.time = event.time;
      if (event.type === "arrival") {
        const index = event.product!; const product = this.config.products[index];
        const quantity = Math.min(product.batchSize, product.quantity - this.introduced[index]);
        if (quantity <= 0) continue;
        this.introduced[index] = Math.min(product.quantity, this.introduced[index] + quantity);
        const enough = (product.materials ?? []).every((material) => {
          const available = this.materials[material.material];
          const required = quantity * material.perUnit;
          return available + Math.max(available, required) * Number.EPSILON * 8 >= required;
        });
        const lot: LotState = { id: ++this.nextLot, product: product.code, quantity, stage: 0, status: enough ? "transport" : "waiting_material", from: "__entrada__", machine: product.operations[0].machine, startedAt: event.time, endsAt: event.time + this.config.transportTime };
        this.lots.set(lot.id, lot);
        this.lotEnteredAt[lot.id] = event.time;
        this.arrived++;
        if (enough) {
          for (const material of product.materials ?? []) this.materials[material.material] = Math.max(0, this.materials[material.material] - quantity * material.perUnit);
          this.visualTransfers.push({ id: lot.id, product: lot.product, from: "__entrada__", machine: lot.machine, startedAt: lot.startedAt });
          this.schedule({ type: "transfer", lot, time: lot.endsAt });
        }
        const roundingTolerance = Math.max(product.quantity, product.batchSize) * Number.EPSILON * 8;
        if (product.quantity - this.introduced[index] > roundingTolerance) this.schedule({ type: "arrival", product: index, time: event.time + product.arrivalInterval });
      } else if (event.type === "finish") {
        const lot = event.lot!; const machine = this.machines[lot.machine];
        const procDuration = Math.max(0, lot.endsAt - lot.startedAt);
        machine.processing = null; machine.completed++; machine.state = "idle";
        const product = this.config.products.find((p) => p.code === lot.product)!;
        const from = lot.machine; lot.stage++;
        if (lot.stage === product.operations.length) {
          this.lots.delete(lot.id); this.finished++; this.finishedQuantity += lot.quantity;
          this.finishedByProduct[lot.product] = (this.finishedByProduct[lot.product] ?? 0) + lot.quantity;
          const entered = this.lotEnteredAt[lot.id];
          if (entered !== undefined) this.leadTimes.push(Math.max(0, event.time - entered));
        } else {
          lot.status = "transport"; lot.from = from; lot.machine = product.operations[lot.stage].machine;
          lot.startedAt = event.time; lot.endsAt = event.time + (product.operations[lot.stage - 1].transferTime ?? this.config.transportTime);
          this.visualTransfers.push({ id: lot.id, product: lot.product, from, machine: lot.machine, startedAt: lot.startedAt });
          this.schedule({ type: "transfer", lot, time: lot.endsAt });
        }

        const mp = this.config.maintenanceProfile;
        if (mp && mp.mode !== "none" && mp.breakdownInterval && mp.breakdownInterval > 0) {
          this.machineWorkAccum[machine.code] = (this.machineWorkAccum[machine.code] ?? 0) + procDuration;
          const decayFactor = mp.mode === "corrective" ? 1.0 : mp.mode === "preventive" ? 0.55 : 0.40;
          const wearDelta = (procDuration / (mp.breakdownInterval * 2.4)) * 20 * decayFactor;
          machine.durabilityPct = Math.max(5, Number((machine.durabilityPct - wearDelta).toFixed(2)));
          const nextBrk = this.machineNextBreakdownAt[machine.code];
          if (nextBrk !== undefined && this.machineWorkAccum[machine.code] >= nextBrk) {
            const repairDur = mp.repairDuration ?? 1;
            machine.state = "breakdown";
            machine.breakdowns++;
            machine.downtimeTotal += repairDur;
            this.totalBreakdowns++;
            this.totalDowntime += repairDur;
            this.maintenanceCost += mp.repairCost ?? 0;
            this.machineNextBreakdownAt[machine.code] = nextBrk + mp.breakdownInterval;
            this.timeline.push({ machine: machine.code, kind: "breakdown", start: event.time, end: event.time + repairDur });
            this.schedule({ type: "repair_done", machineCode: machine.code, time: event.time + repairDur });
            continue;
          }
        }
        this.startNext(machine, event.time);
      } else if (event.type === "changeover_done") {
        const machine = this.machines[event.machineCode!];
        machine.state = "idle";
        this.startNext(machine, event.time);
      } else if (event.type === "repair_done") {
        const machine = this.machines[event.machineCode!];
        machine.state = "idle";
        this.startNext(machine, event.time);
      } else {
        this.enqueue(event.lot!, event.lot!.machine, event.time);
      }
    }
    if (this.events.length) this.time = target;
    return this.snapshot();
  }
  snapshot(): SimulationSnapshot {
    const copy = (lot: LotState): LotState => ({ ...lot });
    const machineEntries = Object.entries(this.machines);
    const avgDur = machineEntries.length
      ? machineEntries.reduce((sum, [, m]) => sum + m.durabilityPct, 0) / machineEntries.length
      : 100;
    return {
      time: this.time,
      arrived: this.arrived,
      finished: this.finished,
      finishedQuantity: this.finishedQuantity,
      finishedByProduct: { ...this.finishedByProduct },
      materials: { ...this.materials },
      complete: this.events.length === 0 && this.lots.size === 0,
      blocked: this.events.length === 0 && this.lots.size > 0,
      lots: Array.from(this.lots.values(), copy),
      machines: Object.fromEntries(machineEntries.map(([code, machine]) => [
        code,
        { ...machine, processing: machine.processing ? copy(machine.processing) : null, queue: machine.queue.map(copy) },
      ])),
      totalChangeovers: this.totalChangeovers,
      totalChangeoverTime: this.totalChangeoverTime,
      totalBreakdowns: this.totalBreakdowns,
      totalDowntime: this.totalDowntime,
      maintenanceCost: this.maintenanceCost,
      avgDurabilityPct: Number(avgDur.toFixed(2)),
    };
  }
}

export function computeSimulationKpis(
  timeline: SimulationInterval[],
  leadTimes: number[],
  time: number,
  finishedQuantity: number,
): SimulationKpiReport {
  const denom = time > 1e-9 ? time : 1;
  const stats = new Map<string, { proc: number; co: number; brk: number }>();
  for (const item of timeline) {
    const row = stats.get(item.machine) ?? { proc: 0, co: 0, brk: 0 };
    const clippedStart = Math.max(0, Math.min(item.start, time));
    const clippedEnd = Math.max(clippedStart, Math.min(item.end, time));
    const dur = Math.max(0, clippedEnd - clippedStart);
    if (item.kind === "processing") row.proc += dur;
    else if (item.kind === "changeover") row.co += dur;
    else row.brk += dur;
    stats.set(item.machine, row);
  }
  const perMachine: MachineSimulationKpi[] = [...stats.entries()]
    .sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }))
    .map(([machine, row]) => {
      const busy = Math.min(time, row.proc + row.co);
      const util = time > 1e-9 ? Math.max(0, Math.min(1, busy / denom)) : 0;
      const avail = time > 1e-9 ? Math.max(0, Math.min(1, 1 - row.brk / denom)) : 1;
      return {
        machine,
        processingTime: Number(row.proc.toFixed(2)),
        changeoverTime: Number(row.co.toFixed(2)),
        breakdownTime: Number(row.brk.toFixed(2)),
        utilization: Number(util.toFixed(4)),
        availability: Number(avail.toFixed(4)),
      };
    });
  const bottleneck = perMachine.length
    ? [...perMachine].sort((a, b) => (b.utilization - a.utilization) || (b.processingTime - a.processingTime))[0]
    : null;
  const avgLeadTime = leadTimes.length
    ? Number((leadTimes.reduce((s, v) => s + v, 0) / leadTimes.length).toFixed(2))
    : 0;
  const throughput = time > 1e-9 ? Number((finishedQuantity / time).toFixed(4)) : 0;
  return { perMachine, bottleneck, throughput, avgLeadTime };
}

export type PresentVsOptimizedSimulationReport = {
  horizonUsed: number;
  presentConfig: SimulationConfig;
  optimizedConfig: SimulationConfig;
  presentTimeline: SimulationInterval[];
  optimizedTimeline: SimulationInterval[];
  presentKpis: SimulationKpiReport;
  optimizedKpis: SimulationKpiReport;
  present: {
    makespan: number;
    exceedsHorizonPct: number;
    breakdowns: number;
    downtime: number;
    changeovers: number;
    changeoverTime: number;
    avgDurabilityPct: number;
    maintenanceCost: number;
    estimatedOperationalCost: number;
  };
  optimized: {
    makespan: number;
    exceedsHorizonPct: number;
    breakdowns: number;
    downtime: number;
    changeovers: number;
    changeoverTime: number;
    avgDurabilityPct: number;
    maintenanceCost: number;
    estimatedOperationalCost: number;
  };
  savings: {
    timeSaved: number;
    timeSavedPct: number;
    breakdownsAvoided: number;
    durabilityGainPct: number;
    costSaved: number;
    costSavedPct: number;
  };
};

/**
 * Compara la ejecución de eventos discretos en modo Antes (Presente correctivo + changeover presente)
 * frente a Ahora (Predictivo + changeover SMED), usando la fuente única de supuestos.
 */
export function comparePresentVsOptimizedSimulation(
  baseConfig: SimulationConfig,
  horizon?: number,
  savedPlan?: { config: SimulationConfig; setupCost: number },
): PresentVsOptimizedSimulationReport {
  const uniqueMachines = new Set<string>();
  const machineLoads = new Map<string, number>();
  let totalWork = 0;
  for (const product of baseConfig.products) {
    for (const op of product.operations) {
      uniqueMachines.add(op.machine);
      const load = product.quantity * op.timePerUnit;
      totalWork += load;
      machineLoads.set(op.machine, (machineLoads.get(op.machine) ?? 0) + load);
    }
  }
  const numMachines = Math.max(1, uniqueMachines.size);
  const maxMachineLoad = Math.max(baseConfig.transportTime * 2, ...machineLoads.values(), 1);
  const H = horizon !== undefined && Number.isFinite(horizon) && horizon > 0 ? horizon : maxMachineLoad;

  const corrProfile = MAINTENANCE_PROFILES.corrective;
  const predProfile = MAINTENANCE_PROFILES.predictive;

  const corrInterval = Math.max(1, Number((H * corrProfile.mtbf_fraction).toFixed(3)));
  const corrRepair = Math.max(0.5, Number((corrInterval * (corrProfile.downtime_pct / (100 - corrProfile.downtime_pct))).toFixed(3)));

  const predInterval = Math.max(1, Number((H * predProfile.mtbf_fraction).toFixed(3)));
  const predRepair = Math.max(0.2, Number((predInterval * (predProfile.downtime_pct / (100 - predProfile.downtime_pct))).toFixed(3)));

  const presentConfig: SimulationConfig = {
    ...baseConfig,
    changeoverTime: CHANGEOVER_TIME_PRESENT,
    maintenanceProfile: {
      mode: "corrective",
      breakdownInterval: corrInterval,
      repairDuration: corrRepair,
      repairCost: corrProfile.repair_cost_per_failure,
      preventiveCost: 0,
    },
  };

  const optimizedConfig: SimulationConfig = savedPlan?.config ?? {
    ...baseConfig,
    changeoverTime: CHANGEOVER_TIME_IMPROVED,
    maintenanceProfile: {
      mode: "predictive",
      breakdownInterval: predInterval,
      repairDuration: predRepair,
      repairCost: predProfile.repair_cost_per_failure,
      preventiveCost: numMachines * predProfile.cost_per_machine,
    },
  };

  const pSim = new FactorySimulation(presentConfig);
  const oSim = new FactorySimulation(optimizedConfig);
  const maxAdvance = Math.max(1e9, H * 50 + CHANGEOVER_TIME_PRESENT * 100);
  const pSnap = pSim.advance(maxAdvance);
  const oSnap = oSim.advance(maxAdvance);

  const pCost = Number((pSnap.maintenanceCost + pSnap.totalChangeovers * SETUP_COST_PER_LOT).toFixed(2));
  const oCost = Number((oSnap.maintenanceCost + (savedPlan?.setupCost ?? oSnap.totalChangeovers * SETUP_COST_PER_LOT)).toFixed(2));
  const timeSaved = pSnap.time - oSnap.time;
  const costSaved = pCost - oCost;

  const presentTimeline = pSim.getTimeline();
  const optimizedTimeline = oSim.getTimeline();
  const presentKpis = computeSimulationKpis(presentTimeline, pSim.getLeadTimes(), pSnap.time, pSnap.finishedQuantity);
  const optimizedKpis = computeSimulationKpis(optimizedTimeline, oSim.getLeadTimes(), oSnap.time, oSnap.finishedQuantity);

  return {
    horizonUsed: H,
    presentConfig,
    optimizedConfig,
    presentTimeline,
    optimizedTimeline,
    presentKpis,
    optimizedKpis,
    present: {
      makespan: Number(pSnap.time.toFixed(2)),
      exceedsHorizonPct: H > 0 ? Number((Math.max(0, (pSnap.time - H) / H * 100)).toFixed(2)) : 0,
      breakdowns: pSnap.totalBreakdowns,
      downtime: Number(pSnap.totalDowntime.toFixed(2)),
      changeovers: pSnap.totalChangeovers,
      changeoverTime: Number(pSnap.totalChangeoverTime.toFixed(2)),
      avgDurabilityPct: pSnap.avgDurabilityPct,
      maintenanceCost: Number(pSnap.maintenanceCost.toFixed(2)),
      estimatedOperationalCost: pCost,
    },
    optimized: {
      makespan: Number(oSnap.time.toFixed(2)),
      exceedsHorizonPct: H > 0 ? Number((Math.max(0, (oSnap.time - H) / H * 100)).toFixed(2)) : 0,
      breakdowns: oSnap.totalBreakdowns,
      downtime: Number(oSnap.totalDowntime.toFixed(2)),
      changeovers: oSnap.totalChangeovers,
      changeoverTime: Number(oSnap.totalChangeoverTime.toFixed(2)),
      avgDurabilityPct: oSnap.avgDurabilityPct,
      maintenanceCost: Number(oSnap.maintenanceCost.toFixed(2)),
      estimatedOperationalCost: oCost,
    },
    savings: {
      timeSaved: Number(timeSaved.toFixed(2)),
      timeSavedPct: pSnap.time > 0 ? Number((timeSaved / pSnap.time * 100).toFixed(2)) : 0,
      breakdownsAvoided: pSnap.totalBreakdowns - oSnap.totalBreakdowns,
      durabilityGainPct: Number((oSnap.avgDurabilityPct - pSnap.avgDurabilityPct).toFixed(2)),
      costSaved: Number(costSaved.toFixed(2)),
      costSavedPct: pCost > 0 ? Number((costSaved / pCost * 100).toFixed(2)) : 0,
    },
  };
}

/* ------------------------------------------------------------------------------------------------
 * Comparación Integral de Planificación (Antes: referencia independiente vs. Después: corrida principal)
 * y Modo Aislado de Política Operativa (mismo plan, orden, lotes y liberaciones; solo cambia la política).
 * Todas las diferencias son con signo (Después − Antes); nunca se recortan a cero.
 * ---------------------------------------------------------------------------------------------- */

export type SimulationRunMetrics = {
  makespan: number;
  completedWithinHorizon: boolean;
  finishedWithinHorizon: number;
  expectedQuantity: number;
  overrunSeconds: number;
  breakdowns: number;
  downtime: number;
  changeovers: number;
  changeoverTime: number;
  avgDurabilityPct: number;
  repairCost: number;
  setupCost: number;
  operationalSubtotal: number;
};

function runConfigMetrics(config: SimulationConfig, horizon: number, setupRate: number, setupCostOverride?: number) {
  const expected = config.products.reduce((sum, product) => sum + product.quantity, 0);
  const simulation = new FactorySimulation(config);
  const atHorizon = simulation.advance(horizon);
  const finishedWithinHorizon = atHorizon.finishedQuantity;
  const completedWithinHorizon = atHorizon.complete && Math.abs(finishedWithinHorizon - expected) <= 1e-6;
  const periodTimeline = simulation.getTimeline().map(item => ({ ...item, end: Math.min(item.end, horizon) }))
    .filter(item => item.start < horizon && item.end > item.start);
  const periodLeadTimes = simulation.getLeadTimes();
  const finalSnap = atHorizon.complete ? atHorizon : simulation.advance(Math.max(1e9, horizon * 50));
  const setupCost = setupCostOverride ?? atHorizon.totalChangeovers * setupRate;
  const metrics: SimulationRunMetrics = {
    makespan: Number(finalSnap.time.toFixed(2)),
    completedWithinHorizon,
    finishedWithinHorizon: Number(finishedWithinHorizon.toFixed(4)),
    expectedQuantity: Number(expected.toFixed(4)),
    overrunSeconds: Number(Math.max(0, finalSnap.time - horizon).toFixed(2)),
    breakdowns: atHorizon.totalBreakdowns,
    downtime: Number(periodTimeline.filter(item => item.kind === "breakdown").reduce((sum, item) => sum + item.end - item.start, 0).toFixed(2)),
    changeovers: atHorizon.totalChangeovers,
    changeoverTime: Number(periodTimeline.filter(item => item.kind === "changeover").reduce((sum, item) => sum + item.end - item.start, 0).toFixed(2)),
    avgDurabilityPct: atHorizon.avgDurabilityPct,
    repairCost: Number(atHorizon.maintenanceCost.toFixed(2)),
    setupCost: Number(setupCost.toFixed(2)),
    operationalSubtotal: Number((atHorizon.maintenanceCost + setupCost).toFixed(2)),
  };
  const timeline = simulation.getTimeline();
  const kpis = computeSimulationKpis(periodTimeline, periodLeadTimes, horizon, finishedWithinHorizon);
  return { metrics, timeline, kpis };
}

function signedDelta(after: SimulationRunMetrics, before: SimulationRunMetrics) {
  return {
    makespan: Number((after.makespan - before.makespan).toFixed(2)),
    finishedWithinHorizon: Number((after.finishedWithinHorizon - before.finishedWithinHorizon).toFixed(4)),
    overrunSeconds: Number((after.overrunSeconds - before.overrunSeconds).toFixed(2)),
    breakdowns: after.breakdowns - before.breakdowns,
    downtime: Number((after.downtime - before.downtime).toFixed(2)),
    changeovers: after.changeovers - before.changeovers,
    changeoverTime: Number((after.changeoverTime - before.changeoverTime).toFixed(2)),
    avgDurabilityPct: Number((after.avgDurabilityPct - before.avgDurabilityPct).toFixed(2)),
    repairCost: Number((after.repairCost - before.repairCost).toFixed(2)),
    setupCost: Number((after.setupCost - before.setupCost).toFixed(2)),
    operationalSubtotal: Number((after.operationalSubtotal - before.operationalSubtotal).toFixed(2)),
  };
}

export type IntegralPlanComparisonReport = {
  kind: "integral";
  horizonUsed: number;
  beforeConfig: SimulationConfig;
  afterConfig: SimulationConfig;
  beforeTimeline: SimulationInterval[];
  afterTimeline: SimulationInterval[];
  beforeKpis: SimulationKpiReport;
  afterKpis: SimulationKpiReport;
  before: SimulationRunMetrics;
  after: SimulationRunMetrics;
  delta: ReturnType<typeof signedDelta>;
  samePlan: boolean;
};

/**
 * Compara dos planes distintos (cantidades x_ref vs. x* de la corrida principal) en el mismo motor DES,
 * misma ventana W, rutas y parámetros de máquina. Antes y Después pueden tener cantidades diferentes.
 */
export function compareIntegralPlansSimulation(
  beforeConfig: SimulationConfig,
  afterConfig: SimulationConfig,
  horizon: number,
  options: { setupRate?: number; beforeSetupCost?: number; afterSetupCost?: number } = {},
): IntegralPlanComparisonReport {
  const setupRate = options.setupRate ?? SETUP_COST_PER_LOT;
  const before = runConfigMetrics(beforeConfig, horizon, setupRate, options.beforeSetupCost);
  const after = runConfigMetrics(afterConfig, horizon, setupRate, options.afterSetupCost);
  const key = (config: SimulationConfig) => JSON.stringify(config.products.map((p) => [p.code, p.quantity]));
  return {
    kind: "integral",
    horizonUsed: horizon,
    beforeConfig,
    afterConfig,
    beforeTimeline: before.timeline,
    afterTimeline: after.timeline,
    beforeKpis: before.kpis,
    afterKpis: after.kpis,
    before: before.metrics,
    after: after.metrics,
    delta: signedDelta(after.metrics, before.metrics),
    samePlan: key(beforeConfig) === key(afterConfig),
  };
}

export type OperatingPolicy = {
  label: string;
  maintenanceMode: "none" | "corrective" | "preventive" | "predictive";
  changeoverTime: number;
};

export type IsolatedPolicyComparisonReport = {
  kind: "isolated";
  horizonUsed: number;
  frozenProducts: SimulationConfig["products"];
  baseline: { policy: OperatingPolicy; config: SimulationConfig; metrics: SimulationRunMetrics; timeline: SimulationInterval[]; kpis: SimulationKpiReport };
  alternative: { policy: OperatingPolicy; config: SimulationConfig; metrics: SimulationRunMetrics; timeline: SimulationInterval[]; kpis: SimulationKpiReport };
  delta: ReturnType<typeof signedDelta>;
};

function applyPolicy(frozen: SimulationConfig, policy: OperatingPolicy, horizon: number): SimulationConfig {
  const profile = policy.maintenanceMode === "none" ? null : MAINTENANCE_PROFILES[policy.maintenanceMode];
  const interval = profile ? Math.max(1, Number((horizon * profile.mtbf_fraction).toFixed(3))) : 0;
  return {
    ...frozen,
    // Productos, cantidades, orden, tamaños de lote y liberaciones se copian sin modificar.
    products: frozen.products.map((product) => ({ ...product, operations: product.operations.map((op) => ({ ...op })) })),
    changeoverTime: policy.changeoverTime,
    maintenanceProfile: profile
      ? {
          mode: policy.maintenanceMode,
          breakdownInterval: interval,
          repairDuration: Math.max(0.2, Number((interval * (profile.downtime_pct / (100 - profile.downtime_pct))).toFixed(3))),
          repairCost: profile.repair_cost_per_failure,
          preventiveCost: 0,
        }
      : { mode: "none" },
  };
}

/** Congela plan, orden, lotes y liberaciones; solo cambia mantenimiento y/o tiempo de cambio (SMED). */
export function compareIsolatedPolicySimulation(
  frozenConfig: SimulationConfig,
  horizon: number,
  baselinePolicy: OperatingPolicy,
  alternativePolicy: OperatingPolicy,
  setupRate: number = SETUP_COST_PER_LOT,
): IsolatedPolicyComparisonReport {
  const baseConfig = applyPolicy(frozenConfig, baselinePolicy, horizon);
  const altConfig = applyPolicy(frozenConfig, alternativePolicy, horizon);
  const base = runConfigMetrics(baseConfig, horizon, setupRate);
  const alt = runConfigMetrics(altConfig, horizon, setupRate);
  return {
    kind: "isolated",
    horizonUsed: horizon,
    frozenProducts: frozenConfig.products,
    baseline: { policy: baselinePolicy, config: baseConfig, metrics: base.metrics, timeline: base.timeline, kpis: base.kpis },
    alternative: { policy: alternativePolicy, config: altConfig, metrics: alt.metrics, timeline: alt.timeline, kpis: alt.kpis },
    delta: signedDelta(alt.metrics, base.metrics),
  };
}
