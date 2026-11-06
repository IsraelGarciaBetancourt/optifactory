export type ProjectUnits = {
  currency: "USD";
  time_unit: "unconfirmed" | "seconds" | "minutes" | "hours";
  quantity_unit: "unconfirmed" | "units" | "meters" | "kilometers";
};
export const defaultUnits: ProjectUnits = { currency: "USD", time_unit: "unconfirmed", quantity_unit: "unconfirmed" };
export const timeLabels: Record<ProjectUnits["time_unit"], string> = { unconfirmed: "Sin confirmar", seconds: "Segundos", minutes: "Minutos", hours: "Horas" };
export const quantityLabels: Record<ProjectUnits["quantity_unit"], string> = { unconfirmed: "Sin confirmar", units: "Unidades", meters: "Metros", kilometers: "Kilómetros" };
