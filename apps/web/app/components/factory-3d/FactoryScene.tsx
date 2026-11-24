"use client";

import { Suspense, useEffect, useMemo, useRef, useState, type ComponentRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls, useGLTF } from "@react-three/drei";
import {
  CanvasTexture,
  Color,
  Group,
  LinearFilter,
  Material,
  Mesh,
  MeshStandardMaterial,
  OrthographicCamera,
  PCFShadowMap,
  SRGBColorSpace,
  Vector3,
} from "three";
import type { SimulationConfig, SimulationSnapshot, TransferEvent } from "../../lib/factory-simulation";
import type { ImportedSimulation } from "../../lib/production-resources-types";

export type SceneMachine = { code: string; associated: boolean; utilization: number | null };
export type CameraPreset = "iso" | "top" | "focus";

type PositionedMachine = SceneMachine & {
  x: number;
  z: number;
  color: string;
  model: string;
  order: number | null;
  trackX?: number;
  trackZ?: number;
  spineZ?: number;
};

type FactorySceneProps = {
  machines: SceneMachine[];
  selected: string;
  onSelect: (code: string) => void;
  config: SimulationConfig | null;
  snapshot: SimulationSnapshot | null;
  transfers: TransferEvent[];
  playing: boolean;
  layout?: ImportedSimulation["machines"];
  cameraPreset?: CameraPreset;
  cameraTrigger?: number;
};

const base = "/models/factory-kit/";
const models = ["machine", "machine-window", "machine-fortified", "machine-window-bar", "machine-connection-hole", "machine-connection-pipe"];
const extraAssets = ["conveyor-long", "screen-panel-small", "box-large"];
const colors = ["#38bdf8", "#fb923c", "#a78bfa", "#34d399"];
const lotColors = ["#f59e0b", "#0d9488", "#e11d48", "#6366f1", "#0f62fe"];

// Preload all GLB models at module scope so Suspense never re-suspends mid-render.
for (const name of [...models, ...extraAssets]) {
  useGLTF.preload(`${base}${name}.glb`);
}

function Asset({ name, position, scale = 1, rotation = 0 }: { name: string; position: [number, number, number]; scale?: number | [number, number, number]; rotation?: number }) {
  const { scene } = useGLTF(`${base}${name}.glb`);
  const object = useMemo(() => scene.clone(true), [scene]);
  return <primitive object={object} position={position} scale={scale} rotation={[0, rotation, 0]} />;
}

/** Bobina 3D de cable eléctrico (tambor central + bridas laterales) para lotes en planta. */
function ReelMesh({ position, color, scale = 1 }: { position: [number, number, number] | Vector3; color: string; scale?: number }) {
  const flangeColor = "#334155";
  const r = 0.12 * scale;
  const w = 0.22 * scale;
  return (
    <group position={position}>
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[r * 0.72, r * 0.72, w, 16]} />
        <meshStandardMaterial color={color} roughness={0.35} metalness={0.15} />
      </mesh>
      <mesh position={[-w * 0.45, 0, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[r, r, 0.03 * scale, 16]} />
        <meshStandardMaterial color={flangeColor} roughness={0.5} metalness={0.4} />
      </mesh>
      <mesh position={[w * 0.45, 0, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[r, r, 0.03 * scale, 16]} />
        <meshStandardMaterial color={flangeColor} roughness={0.5} metalness={0.4} />
      </mesh>
    </group>
  );
}

function Machine({
  item,
  selected,
  onSelect,
  snapshot,
  playing,
}: {
  item: PositionedMachine;
  selected: boolean;
  onSelect: () => void;
  snapshot: SimulationSnapshot | null;
  playing: boolean;
}) {
  const { scene } = useGLTF(`${base}${item.model}.glb`);
  const haloRef = useRef<Mesh>(null);
  const beaconRef = useRef<Mesh>(null);

  const object = useMemo(() => {
    const copy = scene.clone(true);
    copy.traverse((child) => {
      if (!(child instanceof Mesh)) return;
      child.castShadow = true;
      const tint = (material: Material) => {
        const cloned = material.clone();
        if (cloned instanceof MeshStandardMaterial) {
          cloned.color.lerp(new Color(item.associated ? item.color : "#94a3b8"), item.associated ? 0.24 : 0.45);
        }
        return cloned;
      };
      child.material = Array.isArray(child.material) ? child.material.map(tint) : tint(child.material);
    });
    return copy;
  }, [scene, item.color, item.associated]);

  useEffect(() => () => {
    object.traverse((child) => {
      if (child instanceof Mesh) (Array.isArray(child.material) ? child.material : [child.material]).forEach((material) => material.dispose());
    });
  }, [object]);

  const state = snapshot?.machines[item.code];
  const beaconColor = !state
    ? (item.associated ? "#10b981" : "#94a3b8")
    : state.state === "breakdown"
      ? "#ef4444"
      : state.state === "changeover"
        ? "#8b5cf6"
        : state.processing
          ? "#f59e0b"
          : "#10b981";
  const beaconEmissive = !state
    ? "#059669"
    : state.state === "breakdown"
      ? "#b91c1c"
      : state.state === "changeover"
        ? "#6d28d9"
        : state.processing
          ? "#b45309"
          : "#047857";

  useFrame((frameState) => {
    const t = frameState.clock.elapsedTime;
    if (haloRef.current) {
      const mat = haloRef.current.material as MeshStandardMaterial;
      if (state?.state === "breakdown") {
        mat.opacity = 0.45 + 0.35 * Math.sin(t * 7);
      } else if (state?.processing && playing) {
        mat.opacity = 0.35 + 0.2 * Math.sin(t * 4);
      } else {
        mat.opacity = selected ? 0.55 : item.associated ? 0.22 : 0.08;
      }
    }
    if (beaconRef.current) {
      const mat = beaconRef.current.material as MeshStandardMaterial;
      if (state?.state === "breakdown" || state?.state === "changeover") {
        mat.emissiveIntensity = 0.7 + 0.6 * Math.sin(t * 6);
      } else {
        mat.emissiveIntensity = state?.processing ? 0.75 : 0.35;
      }
    }
  });

  return (
    <group
      position={[item.x, 0.14, item.z]}
      onClick={(event) => {
        event.stopPropagation();
        onSelect();
      }}
      onPointerOver={() => {
        document.body.style.cursor = "pointer";
      }}
      onPointerOut={() => {
        document.body.style.cursor = "auto";
      }}
    >
      {/* Bay concrete plinth */}
      <mesh receiveShadow position={[0, -0.07, 0]}>
        <cylinderGeometry args={[1.06, 1.12, 0.14, 32]} />
        <meshStandardMaterial color={item.associated ? "#dce6f2" : "#e2e8f0"} roughness={0.65} />
      </mesh>
      {/* Status glowing halo ring */}
      <mesh ref={haloRef} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}>
        <ringGeometry args={[0.92, 1.07, 36]} />
        <meshStandardMaterial
          color={selected ? "#0f62fe" : beaconColor}
          emissive={selected ? "#0f62fe" : beaconEmissive}
          emissiveIntensity={selected ? 0.85 : 0.45}
          transparent
          opacity={0.35}
        />
      </mesh>
      <primitive object={object} />
      <mesh ref={beaconRef} position={[0.47, 1.38, 0]}>
        <sphereGeometry args={[0.115, 14, 10]} />
        <meshStandardMaterial color={beaconColor} emissive={beaconEmissive} emissiveIntensity={0.5} />
      </mesh>
    </group>
  );
}

function drawRoundedPill(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

/**
 * Pure WebGL billboard sprite label rendered via CanvasTexture (zero React DOM portals).
 */
function LabelSprite({
  position,
  title,
  subText,
  dotColor,
  selected = false,
}: {
  position: [number, number, number];
  title: string;
  subText?: string | null;
  dotColor?: string;
  selected?: boolean;
}) {
  const spriteData = useMemo(() => {
    if (typeof document === "undefined") return null;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    const titleFont = "700 30px system-ui, -apple-system, 'Segoe UI', sans-serif";
    const subFont = "600 22px system-ui, -apple-system, 'Segoe UI', sans-serif";
    ctx.font = titleFont;
    const titleW = ctx.measureText(title).width;
    ctx.font = subFont;
    const subW = subText ? ctx.measureText(subText).width : 0;

    const padX = 24;
    const dotSpace = dotColor ? 26 : 0;
    const contentW = Math.max(titleW + dotSpace, subW);
    const canvasW = Math.max(152, Math.ceil(contentW + padX * 2 + 12));
    const canvasH = subText ? 106 : 68;
    canvas.width = canvasW;
    canvas.height = canvasH;

    const pillX = 6;
    const pillY = 6;
    const pillW = canvasW - 12;
    const pillH = canvasH - 12;

    ctx.save();
    ctx.shadowColor = "rgba(15, 23, 42, 0.18)";
    ctx.shadowBlur = 8;
    ctx.shadowOffsetY = 2;
    drawRoundedPill(ctx, pillX, pillY, pillW, pillH, Math.min(24, pillH / 2));
    ctx.fillStyle = selected ? "rgba(239, 246, 255, 0.97)" : "rgba(255, 255, 255, 0.94)";
    ctx.fill();
    ctx.restore();

    drawRoundedPill(ctx, pillX, pillY, pillW, pillH, Math.min(24, pillH / 2));
    ctx.lineWidth = selected ? 3.5 : 2.2;
    ctx.strokeStyle = selected ? "#0f62fe" : "rgba(148, 163, 184, 0.78)";
    ctx.stroke();

    const titleRowY = subText ? pillY + 33 : canvasH / 2 + 10;
    const totalTitleRowW = titleW + dotSpace;
    const startX = (canvasW - totalTitleRowW) / 2;

    if (dotColor) {
      ctx.beginPath();
      ctx.arc(startX + 8, titleRowY - 10, 7.5, 0, Math.PI * 2);
      ctx.fillStyle = dotColor;
      ctx.fill();
    }

    ctx.font = titleFont;
    ctx.fillStyle = selected ? "#0b46b5" : "#0f172a";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(title, startX + dotSpace, titleRowY);

    if (subText) {
      ctx.font = subFont;
      ctx.fillStyle = "#475569";
      const subX = (canvasW - subW) / 2;
      ctx.fillText(subText, subX, pillY + 72);
    }

    const texture = new CanvasTexture(canvas);
    texture.colorSpace = SRGBColorSpace;
    texture.minFilter = LinearFilter;
    texture.needsUpdate = true;

    const worldHeight = subText ? 0.86 : 0.56;
    const worldWidth = worldHeight * (canvasW / canvasH);
    return { texture, worldWidth, worldHeight };
  }, [title, subText, dotColor, selected]);

  useEffect(() => {
    return () => {
      spriteData?.texture.dispose();
    };
  }, [spriteData]);

  if (!spriteData) return null;

  return (
    <sprite position={position} scale={[spriteData.worldWidth, spriteData.worldHeight, 1]} renderOrder={10}>
      <spriteMaterial map={spriteData.texture} transparent depthTest={false} depthWrite={false} />
    </sprite>
  );
}

/**
 * Pure WebGL machine and port labels (zero nested React roots).
 */
function MachineLabels({
  machines,
  selected,
  snapshot,
  input,
  output,
  showPorts,
}: {
  machines: PositionedMachine[];
  selected: string;
  snapshot: SimulationSnapshot | null;
  input: [number, number, number];
  output: [number, number, number];
  showPorts: boolean;
}) {
  return (
    <>
      {machines.map((item) => {
        const state = snapshot?.machines[item.code];
        const isSelected = selected === item.code;
        const isAlert = state?.state === "breakdown" || state?.state === "changeover";
        const dotColor = !state
          ? (item.associated ? "#10b981" : "#94a3b8")
          : state.state === "breakdown"
            ? "#ef4444"
            : state.state === "changeover"
              ? "#8b5cf6"
              : state.processing
                ? "#f59e0b"
                : "#10b981";
        const statusText = !state
          ? null
          : state.state === "breakdown"
            ? "Parada"
            : state.state === "changeover"
              ? "Cambio"
              : state.processing
                ? "Ocupada"
                : "Libre";
        const subText =
          state && (isSelected || isAlert || state.queue.length > 0)
            ? `${statusText ?? ""}${state.queue.length > 0 ? ` · Cola ${state.queue.length}` : ""}${isSelected ? ` · ${Math.round(state.durabilityPct)}%` : ""}`
            : null;
        return (
          <LabelSprite
            key={`lbl-${item.code}`}
            position={[item.x, 1.92, item.z]}
            title={`M-${item.code}`}
            subText={subText}
            dotColor={dotColor}
            selected={isSelected}
          />
        );
      })}
      {showPorts && (
        <>
          <LabelSprite key="port-in" position={[input[0], 0.95, input[2]]} title="Entrada" dotColor="#0f62fe" />
          <LabelSprite key="port-out" position={[output[0], 0.95, output[2]]} title="Despacho" dotColor="#0d9488" />
        </>
      )}
    </>
  );
}

function Flow({
  machines,
  config,
  snapshot,
  input,
  output,
  transfers,
  playing,
}: {
  machines: PositionedMachine[];
  config: SimulationConfig | null;
  snapshot: SimulationSnapshot | null;
  input: [number, number, number];
  output: [number, number, number];
  transfers: TransferEvent[];
  playing: boolean;
}) {
  const [visibleTransfers, setVisibleTransfers] = useState<TransferEvent[]>([]);
  useEffect(() => {
    if (transfers.length) setVisibleTransfers((current) => [...current, ...transfers].slice(-60));
  }, [transfers]);
  useEffect(() => {
    if (!config) setVisibleTransfers([]);
  }, [config]);

  const { belts, positions } = useMemo(() => {
    const positions = new Map<string, { track: Vector3; entrance: Vector3; spine: Vector3 }>();
    const associated = machines.filter((m) => m.associated && m.trackX !== undefined && m.trackZ !== undefined);
    associated.forEach((m) => {
      const track = new Vector3(m.trackX!, 0.52, m.trackZ!);
      const spine = new Vector3(m.trackX!, 0.52, m.spineZ ?? 0);
      const direction = new Vector3(m.x - track.x, 0, m.z - track.z);
      const entrance = direction.lengthSq() > 0.0001
        ? track.clone().addScaledVector(direction.normalize(), 0.65)
        : track.clone();
      positions.set(m.code, { track, entrance, spine });
    });

    const unique = new Map<string, { start: Vector3; end: Vector3 }>();
    const add = (start: Vector3, end: Vector3) => {
      if (start.distanceTo(end) < 0.01) return;
      const key = [start, end].map((p) => `${p.x.toFixed(2)},${p.z.toFixed(2)}`).sort().join("|");
      unique.set(key, { start, end });
    };

    if (associated.length > 0) {
      // Orthogonal clean spine conveyor connecting Entrada -> Despacho + perpendicular spurs to bays
      const spineStart = new Vector3(input[0] + 0.35, 0.52, 0);
      const spineEnd = new Vector3(output[0] - 0.35, 0.52, 0);
      add(new Vector3(input[0], 0.52, input[2]), spineStart);
      add(spineStart, spineEnd);
      add(spineEnd, new Vector3(output[0], 0.52, output[2]));

      for (const m of associated) {
        const p = positions.get(m.code);
        if (!p) continue;
        add(p.spine, p.track);
        add(p.track, p.entrance);
      }
    }

    return { belts: Array.from(unique.values()), positions };
  }, [machines, input, output]);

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

  const queueShown = new Map<string, number>();
  let materialShown = 0;
  const visibleLots = [...(snapshot?.lots ?? [])]
    .sort((a, b) => (a.status === "processing" ? 0 : 1) - (b.status === "processing" ? 0 : 1))
    .filter((lot) => {
      if (lot.status === "waiting_material") return materialShown++ < 6;
      if (lot.status === "transport") return false;
      if (lot.status !== "waiting") return true;
      const shown = queueShown.get(lot.machine) ?? 0;
      queueShown.set(lot.machine, shown + 1);
      return shown < 6;
    })
    .slice(0, 120);

  return (
    <>
      {belts.map(({ start, end }, index) => {
        const dx = end.x - start.x;
        const dz = end.z - start.z;
        return (
          <Asset
            key={index}
            name="conveyor-long"
            position={[(start.x + end.x) / 2, 0, (start.z + end.z) / 2]}
            scale={[Math.hypot(dx, dz) / 2, 1, 0.52]}
            rotation={-Math.atan2(dz, dx)}
          />
        );
      })}
      {visibleTransfers.map((transfer) => {
        const target = positions.get(transfer.machine);
        if (!target) return null;
        const source = transfer.from === "__entrada__" ? null : positions.get(transfer.from);
        const points = source
          ? [source.entrance, source.track, source.spine, target.spine, target.track, target.entrance]
          : [new Vector3(input[0], 0.52, input[2]), target.spine, target.track, target.entrance];
        const key = `${transfer.id}:${transfer.startedAt}:${transfer.machine}`;
        const colorIndex = Math.max(0, config?.products.findIndex((p) => p.code === transfer.product) ?? 0);
        return (
          <TransferReel
            key={key}
            points={points}
            color={lotColors[colorIndex % lotColors.length]}
            active={playing || Boolean(snapshot?.complete)}
            positionAlong={positionAlong}
            onDone={() =>
              setVisibleTransfers((current) =>
                current.filter((item) => `${item.id}:${item.startedAt}:${item.machine}` !== key),
              )
            }
          />
        );
      })}
      {snapshot &&
        visibleLots.map((lot) => {
          const target = positions.get(lot.machine);
          if (!target) return null;
          let point: Vector3;
          if (lot.status === "waiting_material") {
            const waiting = snapshot.lots.filter((item) => item.status === "waiting_material");
            const place = waiting.findIndex((item) => item.id === lot.id);
            point = new Vector3(input[0] + (place % 3) * 0.25, 0.55, input[2] - Math.floor(place / 3) * 0.25);
          } else if (lot.status === "processing") {
            point = target.entrance.clone().setY(0.56);
          } else {
            const queue = snapshot.machines[lot.machine]?.queue ?? [];
            const place = queue.findIndex((entry) => entry.id === lot.id);
            const direction = target.track.clone().sub(target.entrance).normalize();
            const side = new Vector3(-direction.z, 0, direction.x);
            point = target.track
              .clone()
              .addScaledVector(side, ((place % 3) - 1) * 0.25)
              .addScaledVector(direction, Math.floor(place / 3) * 0.24)
              .setY(0.56);
          }
          const colorIndex = Math.max(0, config?.products.findIndex((p) => p.code === lot.product) ?? 0);
          return <ReelMesh key={lot.id} position={point} color={lotColors[colorIndex % lotColors.length]} scale={0.95} />;
        })}
    </>
  );
}

function TransferReel({
  points,
  color,
  active,
  positionAlong,
  onDone,
}: {
  points: Vector3[];
  color: string;
  active: boolean;
  positionAlong: (points: Vector3[], fraction: number) => Vector3;
  onDone: () => void;
}) {
  const groupRef = useRef<Group>(null);
  const elapsed = useRef(0);
  const done = useRef(false);
  useFrame((_, delta) => {
    if (!active || done.current) return;
    elapsed.current += Math.min(delta, 0.08);
    const fraction = Math.min(1, elapsed.current / 1.0);
    if (groupRef.current) {
      const pos = positionAlong(points, fraction);
      groupRef.current.position.set(pos.x, 0.58, pos.z);
    }
    if (fraction >= 1) {
      done.current = true;
      onDone();
    }
  });
  return (
    <group ref={groupRef} position={[points[0].x, 0.58, points[0].z]}>
      <ReelMesh position={[0, 0, 0]} color={color} scale={1.15} />
    </group>
  );
}

function CameraRig({
  width,
  depth,
  preset,
  trigger,
  selectedPos,
}: {
  width: number;
  depth: number;
  preset: CameraPreset;
  trigger: number;
  selectedPos?: [number, number] | null;
}) {
  const { camera, size } = useThree();
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null);

  useEffect(() => {
    const ortho = camera as OrthographicCamera;
    const baseZoom = Math.max(14, Math.min(size.width / (width + 4.5), size.height / (depth + 3.5)));
    if (preset === "top") {
      ortho.position.set(0, 26, 0.01);
      controlsRef.current?.target.set(0, 0.3, 0);
      ortho.zoom = baseZoom * 1.04;
    } else if (preset === "focus" && selectedPos) {
      ortho.position.set(selectedPos[0] + 7, 9, selectedPos[1] + 9);
      controlsRef.current?.target.set(selectedPos[0], 0.4, selectedPos[1]);
      ortho.zoom = Math.max(baseZoom * 1.65, 42);
    } else {
      ortho.position.set(12, 15, 17);
      controlsRef.current?.target.set(0, 0.3, 0);
      ortho.zoom = baseZoom;
    }
    ortho.updateProjectionMatrix();
    controlsRef.current?.update();
  }, [camera, size.width, size.height, width, depth, preset, trigger, selectedPos]);

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      target={[0, 0.3, 0]}
      minPolarAngle={0.12}
      maxPolarAngle={Math.PI / 2.15}
      minZoom={10}
      maxZoom={95}
      enablePan={false}
    />
  );
}

export default function FactoryScene({
  machines,
  selected,
  onSelect,
  config,
  snapshot,
  transfers,
  playing,
  layout,
  cameraPreset = "iso",
  cameraTrigger = 0,
}: FactorySceneProps) {
  const { positioned, width, depth, selectedPos } = useMemo(() => {
    const associated = machines.filter((machine) => machine.associated);
    const other = machines.filter((machine) => !machine.associated);
    const originalIndex = new Map(machines.map((machine, index) => [machine.code, index]));
    const style = (machine: SceneMachine) => {
      const index = originalIndex.get(machine.code) ?? 0;
      return { ...machine, color: colors[index % colors.length], model: models[index % models.length] };
    };

    const cols = Math.max(2, Math.ceil(associated.length / 2));
    const spacingX = 2.75;
    const spanX = (cols - 1) * spacingX;

    // Ordered parallel Flow-Shop bays facing central conveyor spine (no crossing conveyors)
    const active: PositionedMachine[] = associated.map((machine, index) => {
      const topRow = index % 2 === 0;
      const colIdx = Math.floor(index / 2);
      const x = -spanX / 2 + colIdx * spacingX;
      const z = topRow ? -2.25 : 2.25;
      const trackZ = topRow ? -0.65 : 0.65;
      return { ...style(machine), x, z, trackX: x, trackZ, spineZ: 0, order: index + 1 };
    });

    const otherCols = Math.max(1, Math.min(6, Math.ceil(Math.sqrt(Math.max(1, other.length)) * 1.4)));
    const inactive: PositionedMachine[] = other.map((machine, index) => ({
      ...style(machine),
      x: (index % otherCols - (otherCols - 1) / 2) * 2.5,
      z: 5.05 + Math.floor(index / otherCols) * 2.35,
      order: null,
    }));

    const imported = layout && machines.every((item) => layout[item.code] && Number.isFinite(Number(layout[item.code].x)) && Number.isFinite(Number(layout[item.code].z)));
    const all: PositionedMachine[] = imported
      ? machines.map((machine, index) => {
          const x = Number(layout![machine.code].x) * 0.75;
          const z = Number(layout![machine.code].z) * 0.75;
          return { ...style(machine), x, z, trackX: x, trackZ: z - 1.3, spineZ: z - 1.6, order: machine.associated ? index + 1 : null };
        })
      : [...active, ...inactive];

    if (!all.length) return { positioned: all, width: 8, depth: 8, selectedPos: null };

    const minX = Math.min(...all.map((m) => m.x)) - 2.4;
    const maxX = Math.max(...all.map((m) => m.x)) + 2.4;
    const minZ = Math.min(...all.map((m) => m.z), -3.1) - 1.2;
    const maxZ = Math.max(...all.map((m) => m.z), 3.1) + 1.4;
    const centerX = (minX + maxX) / 2;
    const centerZ = (minZ + maxZ) / 2;

    const centered = all.map((m) => ({
      ...m,
      x: m.x - centerX,
      z: m.z - centerZ,
      ...(m.order !== null ? { trackX: m.trackX! - centerX, trackZ: m.trackZ! - centerZ, spineZ: (m.spineZ ?? 0) - centerZ } : {}),
    }));
    const sel = centered.find((m) => m.code === selected);

    return {
      positioned: centered,
      width: Math.max(9, maxX - minX),
      depth: Math.max(7, maxZ - minZ),
      selectedPos: sel ? ([sel.x, sel.z] as [number, number]) : null,
    };
  }, [machines, layout, selected]);

  const input = useMemo<[number, number, number]>(() => [-width / 2 + 0.85, 0, 0], [width]);
  const output = useMemo<[number, number, number]>(() => [width / 2 - 0.85, 0, 0], [width]);

  return (
    <Canvas
      shadows={{ type: PCFShadowMap }}
      orthographic
      camera={{ position: [12, 15, 17], zoom: 34, near: 0.1, far: 120 }}
      dpr={[1, 1.5]}
      fallback={<div className="factory-3d-fallback">No se pudo iniciar la vista 3D. Usa la lista de máquinas para consultar los datos.</div>}
    >
      <color attach="background" args={["#dde7f4"]} />
      <ambientLight intensity={1.35} />
      <hemisphereLight args={["#ffffff", "#cbd5e1", 0.75]} />
      <directionalLight
        position={[7, 15, 9]}
        intensity={1.9}
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-18}
        shadow-camera-right={18}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
      />
      <CameraRig width={width} depth={depth} preset={cameraPreset} trigger={cameraTrigger} selectedPos={selectedPos} />

      {/* Industrial floor slab + subtle architectural grid */}
      <mesh receiveShadow position={[0, -0.18, 0]}>
        <boxGeometry args={[width, 0.36, depth]} />
        <meshStandardMaterial color="#eef3f9" roughness={0.85} />
      </mesh>
      <gridHelper args={[Math.max(width, depth), 24, "#cbd8e8", "#e2eaf4"]} position={[0, 0.005, 0]} />
      <mesh position={[0, 0.45, -depth / 2]}>
        <boxGeometry args={[width, 0.9, 0.16]} />
        <meshStandardMaterial color="#cbd8e8" roughness={0.75} />
      </mesh>
      <mesh position={[-width / 2, 0.45, 0]}>
        <boxGeometry args={[0.16, 0.9, depth]} />
        <meshStandardMaterial color="#cbd8e8" roughness={0.75} />
      </mesh>

      {/* Boundary A: Machines (no Html inside Suspense) */}
      <Suspense fallback={null}>
        {positioned.map((item) => (
          <Machine key={item.code} item={item} selected={selected === item.code} onSelect={() => onSelect(item.code)} snapshot={snapshot} playing={playing} />
        ))}
      </Suspense>

      {/* Boundary B: Flow conveyors, 3D reels, and dock assets (no Html inside Suspense) */}
      <Suspense fallback={null}>
        <Flow machines={positioned} config={config} snapshot={snapshot} input={input} output={output} transfers={transfers} playing={playing} />
        <Asset name="screen-panel-small" position={[input[0], 0, -0.75]} scale={0.68} />
        <Asset name="box-large" position={[output[0], 0, 0.65]} scale={0.72} />
      </Suspense>

      {/* HTML labels rendered strictly outside Suspense */}
      <MachineLabels machines={positioned} selected={selected} snapshot={snapshot} input={input} output={output} showPorts={Boolean(config)} />
    </Canvas>
  );
}
