export const productionModelVariables = [
  { name: "Producción", symbol: "x", indices: "pt", description: "Metros a fabricar de cada cable p en el periodo t.", unit: "m" },
  { name: "Ventas sin contrato", symbol: "q", indices: "pnt", description: "Metros a vender de cable p en el mercado opcional n en el periodo t.", unit: "m" },
  { name: "Inventario final", symbol: "I", indices: "pt", description: "Metros almacenados de cable p al cierre del periodo t.", unit: "m" },
  { name: "Activación del lote", symbol: "y", indices: "pt", description: "Indica si el cable p se produce en el periodo t (activa lote mínimo y cambios).", unit: "0 o 1" },
  { name: "Uso regular", symbol: "r", indices: "mt", description: "Tiempo regular asignado a la máquina m en el periodo t.", unit: "s" },
  { name: "Uso extraordinario", symbol: "o", indices: "mt", description: "Tiempo extraordinario asignado a la máquina m en el periodo t.", unit: "s" },
  { name: "Cambios mínimos (modo integrado)", symbol: "k", indices: "mt", description: "Auxiliar continua que acota inferiormente los cambios de formato en máquina m y periodo t (no cuenta transiciones enteras exactas; el DES mide los cambios efectivos).", unit: "cambios" },
];
