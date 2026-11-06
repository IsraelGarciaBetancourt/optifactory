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
type Event = { time: number; seq: number; type: "arrival" | "finish" | "transfer"; product?: number; lot?: LotState };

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
