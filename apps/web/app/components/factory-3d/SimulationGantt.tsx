"use client";

import type { SimulationInterval } from "../../lib/factory-simulation";
import { formatHours } from "../../lib/project-units";

const lotColors = ["#f5b744", "#62c6b9", "#e98875", "#9d8bd2", "#6498d6"];

type SimulationGanttProps = {
  title: string;
  intervals: SimulationInterval[];
  products: string[];
  machines?: string[];
  currentTime?: number;
  horizon?: number;
  maxTime?: number;
};

export function SimulationGantt({
  title,
  intervals,
  products,
  machines: propMachines,
  currentTime,
  horizon,
  maxTime: propMaxTime,
}: SimulationGanttProps) {
  const machines = propMachines && propMachines.length
    ? propMachines
    : Array.from(new Set(intervals.map((i) => i.machine))).sort((a, b) =>
        a.localeCompare(b, undefined, { numeric: true }),
      );

  const computedMax = Math.max(
    1,
    propMaxTime ?? 0,
    horizon ?? 0,
    currentTime ?? 0,
    ...intervals.map((i) => i.end),
  );

  const leftPad = 56;
  const rightPad = 18;
  const topPad = 24;
  const rowHeight = 22;
  const svgWidth = 760;
  const plotWidth = svgWidth - leftPad - rightPad;
  const svgHeight = topPad + Math.max(1, machines.length) * rowHeight + 22;

  const toX = (t: number) => leftPad + (Math.max(0, Math.min(computedMax, t)) / computedMax) * plotWidth;
  const productColorMap = new Map(products.map((p, idx) => [p, lotColors[idx % lotColors.length]]));

  return (
    <div className="sim-gantt">
      <div className="sim-gantt-head">
        <strong>{title}</strong>
        <span>Escala de tiempo: {formatHours(computedMax)}</span>
      </div>
      {machines.length === 0 ? (
        <p style={{ margin: "10px 0 0", fontSize: 12, color: "#4b5f79" }}>Inicia la simulación para ver la línea de tiempo por máquina.</p>
      ) : (
        <div style={{ overflowX: "auto" }} role="region" aria-label={`Cronograma desplazable: ${title}`} tabIndex={0}>
          <svg viewBox={`0 0 ${svgWidth} ${svgHeight}`} className="sim-gantt-svg" role="img" aria-label={title}>
            {/* Grid lines */}
            {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
              const tVal = computedMax * frac;
              const x = toX(tVal);
              return (
                <g key={frac}>
                  <line x1={x} y1={topPad - 4} x2={x} y2={svgHeight - 16} stroke="#e2e8f0" strokeDasharray="3 3" />
                  <text x={x} y={14} textAnchor={frac === 1 ? "end" : "middle"} fill="#64748b" fontSize="9.5">
                    {formatHours(tVal)}
                  </text>
                </g>
              );
            })}

            {/* Machine rows */}
            {machines.map((m, idx) => {
              const y = topPad + idx * rowHeight;
              return (
                <g key={m}>
                  <rect x={leftPad} y={y + 2} width={plotWidth} height={rowHeight - 5} rx={4} fill="#f1f5f9" />
                  <text x={leftPad - 6} y={y + 14} textAnchor="end" fill="#1e293b" fontSize="10.5" fontWeight="700">
                    {m}
                  </text>
                </g>
              );
            })}

            {/* Event bars */}
            {intervals.map((item, idx) => {
              const rowIdx = machines.indexOf(item.machine);
              if (rowIdx < 0) return null;
              const y = topPad + rowIdx * rowHeight + 3;
              const x1 = toX(item.start);
              const x2 = toX(currentTime !== undefined ? Math.min(item.end, currentTime) : item.end);
              const width = Math.max(1.5, x2 - x1);
              if (currentTime !== undefined && item.start > currentTime) return null;
              const fill =
                item.kind === "breakdown"
                  ? "#ef4444"
                  : item.kind === "changeover"
                    ? "#8b5cf6"
                    : productColorMap.get(item.product ?? "") ?? "#0f62fe";
              return (
                <rect key={`${item.machine}-${idx}`} x={x1} y={y} width={width} height={rowHeight - 7} rx={3} fill={fill} opacity={0.92}>
                  <title>{`${item.machine} · ${item.kind === "breakdown" ? "Parada" : item.kind === "changeover" ? "Cambio" : `Prod. ${item.product ?? ""}`} (${formatHours(item.start)}–${formatHours(item.end)})`}</title>
                </rect>
              );
            })}

            {/* Horizon dashed marker */}
            {horizon !== undefined && horizon > 0 && horizon <= computedMax && (
              <g>
                <line x1={toX(horizon)} y1={topPad - 4} x2={toX(horizon)} y2={svgHeight - 8} stroke="#e11d48" strokeWidth="1.5" strokeDasharray="5 3" />
                <text x={toX(horizon)} y={svgHeight - 2} textAnchor={horizon > computedMax * 0.9 ? "end" : "middle"} fill="#b91c3c" fontSize="9.5" fontWeight="700">
                  Ventana ({formatHours(horizon)})
                </text>
              </g>
            )}

            {/* Live current time line */}
            {currentTime !== undefined && currentTime > 0 && (
              <line x1={toX(currentTime)} y1={topPad - 4} x2={toX(currentTime)} y2={svgHeight - 14} stroke="#0c1829" strokeWidth="1.8" />
            )}
          </svg>
        </div>
      )}
    </div>
  );
}
