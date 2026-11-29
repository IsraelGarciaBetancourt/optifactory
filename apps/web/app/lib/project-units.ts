export type ProjectUnits = {
  currency: "USD";
  time_unit: "unconfirmed" | "seconds" | "minutes" | "hours";
  quantity_unit: "unconfirmed" | "units" | "meters" | "kilometers";
};
export const projectUnits = { currency: "USD", time_unit: "seconds", quantity_unit: "meters" } as const satisfies ProjectUnits;
export const timeLabels: Record<ProjectUnits["time_unit"], string> = { unconfirmed: "Sin confirmar", seconds: "Segundos", minutes: "Minutos", hours: "Horas" };
export const quantityLabels: Record<ProjectUnits["quantity_unit"], string> = { unconfirmed: "Sin confirmar", units: "Unidades", meters: "Metros", kilometers: "Kilómetros" };

export const secondsPerHour = 3600;

export function formatHours(seconds: number): string {
  return `${(seconds / secondsPerHour).toLocaleString("es-PE", { maximumFractionDigits: 2 })} h`;
}
