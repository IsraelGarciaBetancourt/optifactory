export const productionModelVariables = [
  { name: "Producción", symbol: "x", indices: "pt", description: "Cuánto fabricar de cada cable por mes.", unit: "m" },
  { name: "Ventas sin contrato", symbol: "q", indices: "pnt", description: "Cuánto vender de cada cable por mercado y mes.", unit: "m" },
  { name: "Inventario final", symbol: "I", indices: "pt", description: "Cuánto guardar de cada cable al cierre del mes.", unit: "m" },
  { name: "Activación del lote", symbol: "y", indices: "pt", description: "Si se habilita la fabricación de un cable ese mes.", unit: "0 o 1" },
  { name: "Uso regular", symbol: "r", indices: "mt", description: "Tiempo regular que se usa por máquina y mes.", unit: "s" },
  { name: "Uso extraordinario", symbol: "o", indices: "mt", description: "Tiempo extra que se usa por máquina y mes.", unit: "s" },
];
