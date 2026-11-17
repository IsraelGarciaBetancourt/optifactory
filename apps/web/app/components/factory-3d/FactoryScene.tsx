"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, OrbitControls, useGLTF } from "@react-three/drei";
import { Color, Material, Mesh, MeshStandardMaterial, OrthographicCamera, Vector3 } from "three";
import type { SimulationConfig, SimulationSnapshot, TransferEvent } from "../../lib/factory-simulation";
import type { ImportedSimulation } from "../../lib/production-resources-types";

export type SceneMachine = { code: string; associated: boolean; utilization: number | null };
type PositionedMachine = SceneMachine & { x: number; z: number; color: string; model: string; order: number | null; trackX?: number; trackZ?: number };
type FactorySceneProps = { machines: SceneMachine[]; selected: string; onSelect: (code: string) => void; config: SimulationConfig | null; snapshot: SimulationSnapshot | null; transfers: TransferEvent[]; playing: boolean; layout?: ImportedSimulation["machines"] };

const base = "/models/factory-kit/";
const models = ["machine", "machine-window", "machine-fortified", "machine-window-bar", "machine-connection-hole", "machine-connection-pipe"];
const colors = ["#66c8bf", "#ee9677", "#a999d6", "#e7bf69"];

function Asset({ name, position, scale = 1, rotation = 0 }: { name: string; position: [number, number, number]; scale?: number | [number, number, number]; rotation?: number }) {
  const { scene } = useGLTF(`${base}${name}.glb`);
  const object = useMemo(() => scene.clone(true), [scene]);
  return <primitive object={object} position={position} scale={scale} rotation={[0, rotation, 0]} />;
}

function Machine({ item, selected, onSelect, snapshot }: { item: PositionedMachine; selected: boolean; onSelect: () => void; snapshot: SimulationSnapshot | null }) {
  const { scene } = useGLTF(`${base}${item.model}.glb`);
  const object = useMemo(() => {
    const copy = scene.clone(true);
    copy.traverse((child) => {
      if (!(child instanceof Mesh)) return;
      child.castShadow = true;
      const tint = (material: Material) => {
        const cloned = material.clone();
        if (cloned instanceof MeshStandardMaterial) cloned.color.lerp(new Color(item.color), 0.28);
        return cloned;
      };
      child.material = Array.isArray(child.material) ? child.material.map(tint) : tint(child.material);
    });
    return copy;
  }, [scene, item.color]);
  useEffect(() => () => {
    object.traverse((child) => {
      if (child instanceof Mesh) (Array.isArray(child.material) ? child.material : [child.material]).forEach((material) => material.dispose());
    });
  }, [object]);
  const state = snapshot?.machines[item.code];
  return <group position={[item.x, 0.13, item.z]} onClick={(event) => { event.stopPropagation(); onSelect(); }} onPointerOver={() => { document.body.style.cursor = "pointer"; }} onPointerOut={() => { document.body.style.cursor = "auto"; }}>
    <mesh receiveShadow position={[0, -0.06, 0]}><cylinderGeometry args={[1.02, 1.02, 0.12, 32]} /><meshStandardMaterial color={item.associated ? item.color : "#d2d8dc"} /></mesh>
    {(item.associated || selected) && <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}><ringGeometry args={[0.94, 1.04, 32]} /><meshBasicMaterial color={selected ? "#244aaf" : "#ffffff"} /></mesh>}
    <primitive object={object} />
    <mesh position={[0.47, 1.35, 0]}><sphereGeometry args={[0.11, 12, 8]} /><meshStandardMaterial color={!state ? "#aeb6be" : state.processing ? "#f5a335" : "#8dcaa4"} emissive={!state ? "#000000" : state.processing ? "#ad5600" : "#28673f"} emissiveIntensity={0.4} /></mesh>
    <Html position={[0, 1.78, 0]} center style={{ pointerEvents: "none" }}><div className={`factory-3d-label${selected ? " selected" : ""}`}>{item.code}{state && <small>{state.processing ? "Ocupada" : "Libre"}{state.queue.length > 0 ? ` · Cola ${state.queue.length}` : ""}</small>}</div></Html>
  </group>;
}

const lotColors = ["#f5b744", "#62c6b9", "#e98875", "#9d8bd2", "#6498d6"];

function Flow({ machines, config, snapshot, input, transfers, playing }: { machines: PositionedMachine[]; config: SimulationConfig | null; snapshot: SimulationSnapshot | null; input: [number, number, number]; transfers: TransferEvent[]; playing: boolean }) {
  const [visibleTransfers, setVisibleTransfers] = useState<TransferEvent[]>([]);
  useEffect(() => { if (transfers.length) setVisibleTransfers((current) => [...current, ...transfers].slice(-80)); }, [transfers]);
  useEffect(() => { if (!config) setVisibleTransfers([]); }, [config]);
  const { belts, positions } = useMemo(() => {
    const positions = new Map<string, { track: Vector3; entrance: Vector3 }>();
    machines.filter((m) => m.associated && m.trackX !== undefined && m.trackZ !== undefined).forEach((m) => {
      const track = new Vector3(m.trackX!, 0.52, m.trackZ!);
      const direction = new Vector3(m.x - track.x, 0, m.z - track.z).normalize();
      positions.set(m.code, { track, entrance: track.clone().addScaledVector(direction, 0.57) });
    });
    const unique = new Map<string, { start: Vector3; end: Vector3 }>();
    const add = (start: Vector3, end: Vector3) => {
      if (start.distanceTo(end) < 0.001) return;
      const key = [start, end].map((point) => `${point.x.toFixed(3)},${point.z.toFixed(3)}`).sort().join("|");
      unique.set(key, { start, end });
    };
    for (const product of config?.products ?? []) {
      const list = product.operations.map((op) => positions.get(op.machine)).filter((point): point is { track: Vector3; entrance: Vector3 } => !!point);
      if (!list.length) continue;
      add(new Vector3(input[0], 0.52, input[2]), list[0].track);
      list.forEach((point, index) => { add(point.track, point.entrance); if (index > 0) add(list[index - 1].track, point.track); });
    }
    return { belts: Array.from(unique.values()), positions };
  }, [machines, config, input]);
  const positionAlong = (points: Vector3[], fraction: number) => {
    const lengths = points.slice(1).map((p, i) => p.distanceTo(points[i]));
    const total = lengths.reduce((sum, length) => sum + length, 0);
    let remaining = Math.max(0, Math.min(1, fraction)) * total;
    for (let i = 0; i < lengths.length; i++) {
      if (remaining <= lengths[i] || i === lengths.length - 1) return points[i].clone().lerp(points[i + 1], lengths[i] ? remaining / lengths[i] : 0);
      remaining -= lengths[i];
    }
    return points[0];
  };
  // Prioriza los lotes que se mueven y limita los símbolos de cada cola.
  // Los contadores siguen usando el estado completo de la simulación.
  const queueShown = new Map<string, number>();
  let materialShown = 0;
  const visibleLots = [...(snapshot?.lots ?? [])]
    .sort((a, b) => (a.status === "transport" ? 0 : a.status === "processing" ? 1 : 2) - (b.status === "transport" ? 0 : b.status === "processing" ? 1 : 2))
    .filter((lot) => {
      if (lot.status === "waiting_material") return materialShown++ < 6;
      if (lot.status === "transport") return false;
      if (lot.status !== "waiting") return true;
      const shown = queueShown.get(lot.machine) ?? 0;
      queueShown.set(lot.machine, shown + 1);
      return shown < 6;
    }).slice(0, 150);
  return <>
    {belts.map(({ start, end }, index) => {
      const dx = end.x - start.x, dz = end.z - start.z;
      return <Asset key={index} name="conveyor-long" position={[(start.x + end.x) / 2, 0, (start.z + end.z) / 2]} scale={[Math.hypot(dx, dz) / 2, 1, 0.55]} rotation={-Math.atan2(dz, dx)} />;
    })}
    {config && <Html position={[input[0], 0.6, input[2]]} center style={{ pointerEvents: "none" }}><div className="factory-3d-label">Entrada</div></Html>}
    {visibleTransfers.map((transfer) => {
      const target = positions.get(transfer.machine);
      if (!target) return null;
      const source = transfer.from === "__entrada__" ? null : positions.get(transfer.from);
      const points = source ? [source.entrance, source.track, target.track, target.entrance] : [new Vector3(input[0], 0.52, input[2]), target.track, target.entrance];
      const key = `${transfer.id}:${transfer.startedAt}:${transfer.machine}`;
      const colorIndex = Math.max(0, config?.products.findIndex((p) => p.code === transfer.product) ?? 0);
      return <TransferCube key={key} points={points} color={lotColors[colorIndex % lotColors.length]} active={playing || Boolean(snapshot?.complete)} positionAlong={positionAlong} onDone={() => setVisibleTransfers((current) => current.filter((item) => `${item.id}:${item.startedAt}:${item.machine}` !== key))} />;
    })}
    {snapshot && visibleLots.map((lot) => {
      const target = positions.get(lot.machine);
      if (!target) return null;
      let point: Vector3;
      if (lot.status === "waiting_material") {
        const waiting = snapshot.lots.filter((item) => item.status === "waiting_material");
        const place = waiting.findIndex((item) => item.id === lot.id);
        point = new Vector3(input[0] + (place % 5) * 0.23, 0.52, input[2] - Math.floor(place / 5) * 0.23);
      } else if (lot.status === "transport") {
        const source = lot.from === "__entrada__" ? null : positions.get(lot.from ?? "");
        const points = source ? [source.entrance, source.track, target.track, target.entrance] : [new Vector3(input[0], 0.52, input[2]), target.track, target.entrance];
        point = positionAlong(points, (snapshot.time - lot.startedAt) / (lot.endsAt - lot.startedAt));
      } else if (lot.status === "processing") {
        point = target.entrance.clone();
      } else {
        const queue = snapshot.machines[lot.machine]?.queue ?? [];
        const place = queue.findIndex((entry) => entry.id === lot.id);
        const direction = target.track.clone().sub(target.entrance).normalize();
        const side = new Vector3(-direction.z, 0, direction.x);
        point = target.track.clone().addScaledVector(side, (place % 5 - 2) * 0.24).addScaledVector(direction, Math.floor(place / 5) * 0.24);
      }
      const colorIndex = Math.max(0, config?.products.findIndex((p) => p.code === lot.product) ?? 0);
      return <mesh key={lot.id} position={point} castShadow><boxGeometry args={[0.2, 0.2, 0.2]} /><meshStandardMaterial color={lotColors[colorIndex % lotColors.length]} /></mesh>;
    })}
  </>;
}

function TransferCube({ points, color, active, positionAlong, onDone }: { points: Vector3[]; color: string; active: boolean; positionAlong: (points: Vector3[], fraction: number) => Vector3; onDone: () => void }) {
  const mesh = useRef<Mesh>(null);
  const elapsed = useRef(0);
  const done = useRef(false);
  useFrame((_, delta) => {
    if (!active || done.current) return;
    elapsed.current += Math.min(delta, 0.1);
    const fraction = Math.min(1, elapsed.current / 1.5);
    mesh.current?.position.copy(positionAlong(points, fraction));
    if (fraction >= 1) { done.current = true; onDone(); }
  });
  return <mesh ref={mesh} position={points[0]} castShadow><boxGeometry args={[0.32, 0.32, 0.32]} /><meshStandardMaterial color={color} /></mesh>;
}

function FitCamera({ width, depth }: { width: number; depth: number }) {
  const { camera, size } = useThree();
  useEffect(() => {
    const ortho = camera as OrthographicCamera;
    ortho.zoom = Math.max(12, Math.min(size.width / (width + 5), size.height / (depth + 4)));
    ortho.updateProjectionMatrix();
  }, [camera, size, width, depth]);
  return null;
}

export default function FactoryScene({ machines, selected, onSelect, config, snapshot, transfers, playing, layout }: FactorySceneProps) {
  const { positioned, width, depth } = useMemo(() => {
    const associated = machines.filter((machine) => machine.associated);
    const other = machines.filter((machine) => !machine.associated);
    const radius = Math.max(2.1, associated.length * 0.52);
    const originalIndex = new Map(machines.map((machine, index) => [machine.code, index]));
    const style = (machine: SceneMachine) => {
      const index = originalIndex.get(machine.code) ?? 0;
      return { ...machine, color: colors[index % colors.length], model: models[index % models.length] };
    };
    const active = associated.map((machine, index) => {
      const angle = -Math.PI / 2 + index * Math.PI * 2 / Math.max(associated.length, 2);
      const dx = Math.cos(angle);
      const dz = Math.sin(angle);
      return { ...style(machine), x: dx * (radius + 1.35), z: dz * (radius + 1.35), trackX: dx * radius, trackZ: dz * radius, order: index + 1 };
    });
    const otherColumns = Math.max(1, Math.min(4, Math.ceil(Math.sqrt(other.length))));
    const inactive = other.map((machine, index) => ({
      ...style(machine),
      x: (index % otherColumns - (otherColumns - 1) / 2) * 2.4,
      z: radius + 4.1 + Math.floor(index / otherColumns) * 2.35,
      order: null,
    }));
    const imported = layout && machines.every((item) => layout[item.code] && Number.isFinite(Number(layout[item.code].x)) && Number.isFinite(Number(layout[item.code].z)));
    const all: PositionedMachine[] = imported ? machines.map((machine, index) => {
      const x = Number(layout![machine.code].x) * 0.75;
      const z = Number(layout![machine.code].z) * 0.75;
      return { ...style(machine), x, z, trackX: x, trackZ: z - 1.3, order: machine.associated ? index + 1 : null };
    }) : [...active, ...inactive];
    if (!all.length) return { positioned: all, width: 5, depth: 5 };
    const minX = Math.min(...all.map((m) => m.x)) - 1.4;
    const maxX = Math.max(...all.map((m) => m.x)) + 1.4;
    const minZ = Math.min(...all.map((m) => m.z)) - 1.4;
    const maxZ = Math.max(...all.map((m) => m.z)) + 1.4;
    const centerX = (minX + maxX) / 2;
    const centerZ = (minZ + maxZ) / 2;
    return {
      positioned: all.map((m) => ({ ...m, x: m.x - centerX, z: m.z - centerZ, ...(m.order !== null ? { trackX: m.trackX! - centerX, trackZ: m.trackZ! - centerZ } : {}) })),
      width: Math.max(5, maxX - minX),
      depth: Math.max(5, maxZ - minZ),
    };
  }, [machines, layout]);
  const input = useMemo<[number, number, number]>(() => [-width / 2 + 0.7, 0, depth / 2 - 0.7], [width, depth]);
  return <Canvas shadows orthographic camera={{ position: [14, 17, 19], zoom: 36, near: 0.1, far: 100 }} dpr={[1, 1.5]} fallback={<div className="factory-3d-fallback">No se pudo iniciar la vista 3D. Usa la lista de máquinas para consultar los datos.</div>}>
    <color attach="background" args={["#eae8f2"]} />
    <ambientLight intensity={1.7} />
    <directionalLight position={[5, 12, 8]} intensity={2.1} castShadow shadow-mapSize={[1024, 1024]} shadow-camera-left={-15} shadow-camera-right={15} shadow-camera-top={15} shadow-camera-bottom={-15} />
    <FitCamera width={width} depth={depth} />
    <OrbitControls makeDefault target={[0, 0.4, 0]} minPolarAngle={0.3} maxPolarAngle={Math.PI / 2.15} minZoom={8} maxZoom={90} enablePan={false} />
    <mesh receiveShadow position={[0, -0.18, 0]}><boxGeometry args={[width, 0.36, depth]} /><meshStandardMaterial color="#e0e2da" /></mesh>
    <mesh position={[0, 0.5, -depth / 2]}><boxGeometry args={[width, 1, 0.18]} /><meshStandardMaterial color="#f4efe6" /></mesh>
    <mesh position={[-width / 2, 0.5, 0]}><boxGeometry args={[0.18, 1, depth]} /><meshStandardMaterial color="#f4efe6" /></mesh>
    <Suspense fallback={null}>
      {positioned.map((item) => <Machine key={item.code} item={item} selected={selected === item.code} onSelect={() => onSelect(item.code)} snapshot={snapshot} />)}
      <Flow machines={positioned} config={config} snapshot={snapshot} input={input} transfers={transfers} playing={playing} />
      <Asset name="screen-panel-small" position={[-width / 2 + 0.7, 0, -depth / 2 + 0.65]} scale={0.65} />
      <Asset name="box-large" position={[width / 2 - 0.65, 0, depth / 2 - 0.65]} scale={0.65} />
    </Suspense>
  </Canvas>;
}
