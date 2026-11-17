/** Simulación determinista de lotes con colas FIFO y capacidad de una operación por máquina. */
export type SimulationOperation = { stage: number; machine: string; timePerUnit: number; transferTime?: number };
export type SimulationProduct = { code: string; quantity: number; batchSize: number; arrivalInterval: number; firstArrival?: number; operations: SimulationOperation[]; materials?: Array<{ material: string; perUnit: number }> };
export type SimulationConfig = { products: SimulationProduct[]; transportTime: number; maxLots?: number; materials?: Array<{ code: string; stock: number; unit: string }> };
export type LotState = {
  id: number; product: string; quantity: number; stage: number;
  status: "waiting" | "processing" | "transport" | "waiting_material";
  machine: string; from?: string; startedAt: number; endsAt: number;
};
export type MachineState = { code: string; processing: LotState | null; queue: LotState[]; completed: number };
export type SimulationSnapshot = { time: number; machines: Record<string, MachineState>; lots: LotState[]; materials: Record<string, number>; arrived: number; finished: number; finishedQuantity: number; complete: boolean; blocked: boolean };
export type TransferEvent = { id: number; product: string; from: string; machine: string; startedAt: number };
type Event = { time: number; seq: number; type: "arrival" | "finish" | "transfer"; product?: number; lot?: LotState };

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

export function checkPlanSchedule(config: SimulationConfig, plan: Array<{ machine_code: string; regular_capacity: number | string; overtime_capacity: number | string; regular_used: number | string; overtime_used: number | string }>): { error: string | null; horizon: number; completion: number | null } {
  const loads = new Map<string, number>();
  for (const product of config.products) for (const operation of product.operations) loads.set(operation.machine, (loads.get(operation.machine) ?? 0) + product.quantity * operation.timePerUnit);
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
  private events: Event[] = [];
  private visualTransfers: TransferEvent[] = [];
  private machines: Record<string, MachineState> = {};
  private lots = new Map<number, LotState>();
  private materials: Record<string, number> = {};
  private introduced: number[];

  constructor(config: SimulationConfig) {
    const error = validateSimulation(config);
    if (error) throw new Error(error);
    this.config = config;
    for (const material of config.materials ?? []) this.materials[material.code] = material.stock;
    this.introduced = config.products.map(() => 0);
    config.products.forEach((product, index) => {
      product.operations.forEach((op) => { this.machines[op.machine] ??= { code: op.machine, processing: null, queue: [], completed: 0 }; });
      this.schedule({ time: product.firstArrival ?? 0, type: "arrival", product: index });
    });
    this.advance(0);
  }
  drainTransfers(): TransferEvent[] { return this.visualTransfers.splice(0); }
  private schedule(event: Omit<Event, "seq">) { this.events.push({ ...event, seq: this.seq++ }); }
  private startNext(machine: MachineState, at: number) {
    if (machine.processing || !machine.queue.length) return;
    const lot = machine.queue.shift()!;
    const product = this.config.products.find((p) => p.code === lot.product)!;
    const duration = product.operations[lot.stage].timePerUnit * lot.quantity;
    lot.status = "processing"; lot.startedAt = at; lot.endsAt = at + duration;
    machine.processing = lot;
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
        this.lots.set(lot.id, lot); this.arrived++;
        if (enough) {
          for (const material of product.materials ?? []) this.materials[material.material] = Math.max(0, this.materials[material.material] - quantity * material.perUnit);
          this.visualTransfers.push({ id: lot.id, product: lot.product, from: "__entrada__", machine: lot.machine, startedAt: lot.startedAt });
          this.schedule({ type: "transfer", lot, time: lot.endsAt });
        }
        const roundingTolerance = Math.max(product.quantity, product.batchSize) * Number.EPSILON * 8;
        if (product.quantity - this.introduced[index] > roundingTolerance) this.schedule({ type: "arrival", product: index, time: event.time + product.arrivalInterval });
      } else if (event.type === "finish") {
        const lot = event.lot!; const machine = this.machines[lot.machine];
        machine.processing = null; machine.completed++;
        const product = this.config.products.find((p) => p.code === lot.product)!;
        const from = lot.machine; lot.stage++;
        if (lot.stage === product.operations.length) {
          this.lots.delete(lot.id); this.finished++; this.finishedQuantity += lot.quantity;
        } else {
          lot.status = "transport"; lot.from = from; lot.machine = product.operations[lot.stage].machine;
          lot.startedAt = event.time; lot.endsAt = event.time + (product.operations[lot.stage - 1].transferTime ?? this.config.transportTime);
          this.visualTransfers.push({ id: lot.id, product: lot.product, from, machine: lot.machine, startedAt: lot.startedAt });
          this.schedule({ type: "transfer", lot, time: lot.endsAt });
        }
        this.startNext(machine, event.time);
      } else {
        this.enqueue(event.lot!, event.lot!.machine, event.time);
      }
    }
    // Once complete, keep the clock at the time of the last event.
    if (this.events.length) this.time = target;
    return this.snapshot();
  }
  snapshot(): SimulationSnapshot {
    const copy = (lot: LotState): LotState => ({ ...lot });
    return { time: this.time, arrived: this.arrived, finished: this.finished, finishedQuantity: this.finishedQuantity, materials: { ...this.materials }, complete: this.events.length === 0 && this.lots.size === 0, blocked: this.events.length === 0 && this.lots.size > 0,
      lots: Array.from(this.lots.values(), copy), machines: Object.fromEntries(Object.entries(this.machines).map(([code, machine]) => [code, { ...machine, processing: machine.processing ? copy(machine.processing) : null, queue: machine.queue.map(copy) }])) };
  }
}
