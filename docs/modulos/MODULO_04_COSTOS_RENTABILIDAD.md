# Módulo 04 — Costos y rentabilidad modelada

## 1. Estado

El módulo está implementado y disponible desde **Costos y rentabilidad**. Usa
el dataset activo de PostgreSQL y no modifica los valores importados.

La implementación fue validada con `Data_Short.xlsx`, versión
`cable_dataset_v1`.

## 2. Propósito

El módulo prepara la interpretación económica que necesitará el optimizador.
Permite comparar precios con costos de producto, analizar el efecto de los
descuentos contractuales y consultar por separado los costos de máquinas e
inventario.

No calcula utilidad neta contable. La medida principal es el **margen directo
modelado**:

```text
Margen directo unitario = precio de venta - costo de producto
Margen directo porcentual = margen directo unitario / precio de venta
```

Esta medida todavía no descuenta costos de máquina, capacidad adicional,
inventario, impuestos ni otros gastos.

## 3. Moneda adoptada

La aplicación interpreta y presenta los valores monetarios en **dólares
estadounidenses (USD)** por decisión del proyecto.

La fuente académica describe costos de producción, costos de producto,
almacenamiento y precios, pero no declara la moneda. Por tanto:

- USD es un supuesto académico del sistema, no una unidad confirmada por la
  fuente;
- los números originales permanecen intactos en PostgreSQL;
- la interfaz identifica visualmente que USD es un supuesto;
- no se aplica conversión ni tipo de cambio.

Fuente del dataset:
<https://data.mendeley.com/datasets/ggfv832bgs/1>

## 4. Funcionalidades

### Margen no contractual

Permite seleccionar producto, mercado y escenario. Muestra por periodo:

- demanda potencial;
- precio de venta en USD;
- costo interpretado del producto;
- margen directo unitario;
- margen porcentual;
- clasificación preliminar de rentabilidad.

También calcula una oportunidad comercial máxima suponiendo que pudiera
atenderse toda la demanda con margen positivo:

- demanda elegible;
- ingreso potencial;
- contribución directa potencial.

Estos totales no consideran capacidad ni constituyen un plan recomendado. El
Módulo 05 decidirá la cantidad realmente producible.

### Economía contractual

Permite seleccionar cliente, producto, escenario y condición contractual.
Aplica el descuento mediante:

```text
Precio contractual efectivo = precio base × (1 - descuento)
```

Con la demanda contractual obligatoria calcula:

- ingreso contractual modelado;
- costo directo de producto;
- contribución directa;
- margen por periodo después del descuento.

La demanda contractual sigue siendo obligatoria aunque el margen directo sea
negativo. La flexibilidad se conserva como condición comercial, pero no reduce
la obligación acordada para este proyecto.

### Parámetros de costo

Presenta sin mezclarlos:

- costo por producto;
- lote mínimo;
- inventario inicial;
- costo y costo incremental por máquina;
- parámetro de almacenamiento.

Los costos de máquina y almacenamiento no se incorporan al margen directo
porque requieren conocer producción, uso de capacidad e inventario del plan.
Sumarlos antes del Módulo 05 podría producir doble conteo.

## 5. API

### `GET /api/v1/economic-analysis/overview`

Devuelve:

- dataset activo;
- metadatos y supuestos económicos;
- resumen de costos y precios;
- costos por producto y máquina;
- parámetro de almacenamiento;
- precios y márgenes directos no contractuales;
- precios y márgenes base contractuales;
- demandas por escenario;
- condiciones de flexibilidad y descuento.

Si no existe un dataset activo, responde `404`.

## 6. Tablas utilizadas

| Tabla | Uso |
|---|---|
| `product_lot_costs` | Costo de producto, lote mínimo y stock inicial |
| `overtime_costs` | Parámetros de costo base e incremental por máquina |
| `holding_costs` | Parámetro de almacenamiento |
| `non_contract_prices` | Precios por producto, mercado y periodo |
| `non_contract_demands` | Oportunidad de demanda por escenario |
| `contract_forecasts` | Precio contractual base |
| `contract_demands` | Demanda contractual obligatoria por escenario |
| `contract_discounts` | Flexibilidad y descuento |
| `datasets` y `dataset_imports` | Versión activa y trazabilidad |

Todas las consultas se filtran por el mismo `dataset_id` activo.

## 7. Datos comprobados en PostgreSQL

| Parámetro | Resultado |
|---|---:|
| Productos con costo | 5 |
| Máquinas con parámetros de costo | 14 |
| Precios no contractuales | 96 |
| Precios contractuales base | 60 |
| Precios no contractuales con margen directo base positivo | 96 |
| Precios contractuales con margen directo base positivo | 60 |
| Costo promedio de producto | 2.30298000 USD |
| Precio no contractual promedio | 3.07175000 USD |
| Precio contractual base promedio | 3.27614000 USD |
| Parámetro de almacenamiento | 0.008333000000 USD |

Que un precio tenga margen directo positivo no garantiza rentabilidad final:
faltan los costos dependientes del plan.

## 8. Componentes implementados

Backend:

- `apps/backend/app/api/v1/economic_analysis.py`;
- `apps/backend/app/services/economic_analysis.py`;
- `apps/backend/app/schemas/economic_analysis.py`;
- `apps/backend/tests/test_economic_analysis.py`.

Frontend:

- `apps/web/app/components/EconomicAnalysisModule.tsx`;
- `apps/web/app/lib/economic-analysis-types.ts`;
- integración en `apps/web/app/page.tsx`;
- estado disponible en `apps/web/app/lib/modules.ts`;
- estilos responsivos en `apps/web/app/globals.css`.

Documentación relacionada:

- [`data-dictionary.md`](../guias/data-dictionary.md);
- [`optimization-assumptions.md`](../guias/optimization-assumptions.md).

## 9. Verificación

Se ejecutaron:

```bash
cd apps/backend
PYTHONPATH=. ../../.venv/bin/pytest -q

cd apps/web
npx tsc --noEmit
npm run build
```

Resultados:

- 9 pruebas backend aprobadas;
- validación TypeScript aprobada;
- compilación de producción de Next.js aprobada;
- servicio validado contra el dataset activo en PostgreSQL.

## 10. Fuera de alcance

M04 no determina todavía:

- cuánto producir o vender;
- uso real de cada máquina;
- costo total de capacidad regular o extraordinaria;
- inventario final y costo total de almacenamiento;
- plan óptimo ni utilidad neta.

Esas cantidades dependen de las variables de decisión del Módulo 05.
