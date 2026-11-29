# Corrección final y evidencias de OptiFactory

29/11/2026. Rama `main`; commit base `f49324b` (v4.1), con los cambios locales enumerados abajo. No se creó commit, no se aplicaron migraciones a una base operativa y no se eliminaron volúmenes.

## Resultado y límites

Se corrigieron el reconocimiento de producción del ANTES al cierre, sus comprobaciones de comparabilidad, el alcance temporal de los indicadores del 3D, la fórmula de U y el desbordamiento móvil del Gantt. Se conservaron el MILP principal, su búsqueda de secuencias, el mejor candidato persistido y su contabilidad.

La aplicación pasó pruebas locales con Pyomo/HiGHS, persistencia aislada, reportes y navegador. Esto no acredita PostgreSQL, Docker ni el despliegue operativo: no estaban disponibles en el entorno. Tampoco acredita costos o capacidades reales de una empresa. La corrida integrada de referencia es **factible**, sin certificado de optimalidad global.

## Correcciones implementadas

### Producción y economía del ANTES

- `apps/web/app/lib/factory-simulation.ts`, `FactorySimulation`: cada snapshot conserva metros terminados por producto (`finishedByProduct`).
- `apps/web/app/lib/production-schedule.ts`, `evaluateConventionalMonth`: evalúa el cierre antes de extender DES para diagnosticar la finalización eventual. Separa `completedByProduct`, `workInProcessByProduct`, `releasedByProduct` y `lateByProduct`. Recorta uso de maquinaria a la ventana y reconoce setup/reparaciones incurridos al cierre, sin eventos futuros.
- `apps/backend/app/services/scenario_solver.py`, `build_independent_reference_plan`: ejecuta DES antes de asignar entregas e inventario. Antes se asignaban con cantidades previstas. Solo metros terminados disponibles pueden atender contratos u opcionales. Ante fallo del DES no crea nuevos metros terminados ni certifica equivalencia; devuelve el error. El stock inicial terminado sigue disponible.

Por producto y período:

\[
Q^{lib}_{pt}=Q^{fin}_{pt}+WIP_{pt},\qquad A_{pt}=I^{fin}_{p,t-1}+Q^{fin}_{pt}.
\]

Las entregas contractuales se asignan primero y las opcionales después, sin superar A. Solo el remanente terminado forma inventario vendible. La producción tardía es lo que termina después de W en la extensión diagnóstica; puede incluir lotes no liberados al cierre y no se debe sumar otra vez al WIP.

**Política contable explícita:** el costo agregado de los metros liberados, incluido WIP, se reconoce como gasto académico del período. No se inventa un porcentaje de avance, valor de reventa del WIP ni ingresos por retrasos. Es una convención de escenario, no contabilidad industrial validada.

**Límite conservado y declarado:** la referencia reinicia la ejecución de cada mes. No transporta el estado físico del WIP ni reanuda máquinas entre meses. WIP/tardíos no se convierten automáticamente en stock siguiente. Con retrasos se marca comparación no equivalente; no se presenta como simulación industrial continua de doce meses.

### Comparabilidad y mínimo opcional

`apps/backend/app/services/before_after.py`, `build_before_after_comparison`:

```python
same_evaluator = before_reference["des_evaluated"] and after_schedule_verified and same_engine
```

Se verifica presencia de los meses guardados del DESPUÉS, finalización dentro de W, uso dentro de capacidad y coincidencia de huella del motor. La comparación completa exige además contratos, lotes mínimos, capacidad, ventana y servicio opcional mínimo del ANTES. Mismo evaluador no significa cumplimiento equivalente.

Se heredan `min_optional_service_pct` y el permiso de ventas opcionales de la corrida. Se verifica sobre ventas entregables:

\[
\sum_{(p,n,t)\in NC}s^{ref}_{pnt}\geq\frac{\alpha}{100}\sum_{(p,n,t)\in NC}D_{pnt}.
\]

El mínimo es global del horizonte, como en el MILP, no por mes. En `contract_only` no se venden opcionales ni se exige ese mínimo. Las regresiones cubren incumplimiento del mínimo y fallo DES.

### 3D y presentación

- `factory-simulation.ts`, `runConfigMetrics` / `compareIntegralPlansSimulation`: costos, fallas, cambios, tiempos, durabilidad y KPI se evalúan al cierre o dentro de W. Makespan/Gantt conservan la prolongación para mostrar retrasos. La nueva prueba contrasta setup/reparaciones 3D con el evaluador económico e incluye eventos posteriores que deben excluirse.
- `FactoryVisualizationModule.tsx`: la fila comercial se denomina **Producción terminada al cierre**, acorde con el dato recibido. El integral usa `before_reference.monthly_plans[].schedule.config` y la secuencia guardada del DESPUÉS. El subtotal operativo 3D sigue siendo setup + reparaciones, no margen empresarial.
- `BeforeAfterStochasticModule.tsx`: muestra previstas, terminadas, WIP, tardías y política contable. El DESPUÉS principal sigue procediendo de la corrida persistida; A/B/C/D no lo sustituyen.
- `globals.css` / `factory-3d/SimulationGantt.tsx`: el grid puede reducirse por debajo del ancho intrínseco del SVG; el desplazamiento queda dentro del cronograma, con región nombrada y accesible por teclado. No se ocultó el desbordamiento a nivel de página.

## Evidencia de función objetivo y restricciones

Fuente: `apps/backend/app/services/production_optimization.py`, `execute_optimization_run`, `inventory_balance_rule`, `machine_balance_rule`, `model.objective`, `model.window_load` y selección de `best_schedule`. Presentación: `ModelModule.tsx`.

Conjuntos P (productos), M (máquinas), T (períodos), NC (ofertas opcionales producto/mercado/período). M_p contiene máquinas de la ruta de p. Variables: producción x, inventario I, ventas s, uso regular r y extra o no negativos; activación y binaria; en integrado, v no negativa para cota de cambios.

F.O. del MILP integrado, con bloque de cambios activo:

\[
\operatorname{MAX}(Z_A)=R_C+\sum_{NC}\pi_{pnt}s_{pnt}
-\sum_{p,t}c_px_{pt}-\sum_{m,t}k_mr_{mt}
-\sum_{m,t}k_m(1+\eta_m)o_{mt}-\sum_{p,t}hI_{pt}
-K\sum_{m,t}v_{mt}-H-\rho\sum_{NC}(D_{pnt}-s_{pnt}).
\]

R_C es ingreso contractual fijo con cumplimiento obligatorio; H es mantenimiento fijo del horizonte (máquinas × cargo configurado). Son constantes de la corrida. Los demás términos dependen de decisiones. Si K y tau son cero no se crea v, y su costo/carga se omite.

**s.t.**, para todos los índices pertinentes:

\[
I_{p,t-1}+x_{pt}=d^C_{pt}+\sum_{n:(p,n,t)\in NC}s_{pnt}+I_{pt},
\quad I_{p,t_0-1}=I^0_p.
\]
\[
0\leq s_{pnt}\leq D_{pnt};\qquad s_{pnt}=0\ \text{si es solo contractual}.
\]
\[
x_{pt}\geq L_p\lambda y_{pt}\ \text{si el lote mínimo está activo};\qquad x_{pt}\leq U_{pt}y_{pt}.
\]
\[
v_{mt}\geq\sum_{p:m\in M_p}y_{pt}-1\ \text{si el bloque de cambios está activo}.
\]
\[
\sum_{p:m\in M_p}a_{pm}x_{pt}+\tau v_{mt}=r_{mt}+o_{mt},\qquad r_{mt}\leq R_{mt},\quad o_{mt}\leq O_{mt}.
\]
\[
r_{mt}+o_{mt}\leq\min(W,R_{mt}+O_{mt}).
\]
\[
\sum_{NC}s_{pnt}\geq\frac{\alpha}{100}\sum_{NC}D_{pnt}\quad\text{si el mínimo opcional está activo y no es solo contractual}.
\]
\[
x,I,s,r,o,v\geq0,\qquad y\in\{0,1\}.
\]

Los reintentos integrados agregan cotas exploratorias `r+o <= factor * min(W,R+O)` en meses seleccionados. No son restricciones empresariales nuevas ni prueba de inviabilidad. Se desactivan al recuperar el candidato elegido y se comprueban las restricciones base y el DES.

Cota corregida de la interfaz, idéntica a Pyomo:

\[
U_{pt}=\min_{m\in M_p}\frac{\max(0,R^{ef}_{mt}+O^{ef}_{mt}-\tau^{leg})}{a_{pm}}.
\]

En integrado tau_leg = 0. En legacy se reserva preparación por activación, se cobra setup por y y se aplica reducción agregada por parada cuando corresponde. No se confunde ese modelo con la secuencia DES. Unidades: x/I/s/U en metros; a en s/m; R/O/r/o/W/tau en segundos; c/h/rho en USD/m; k en USD/s; K en USD/cambio; H en USD; v e y adimensionales.

El efectivo reemplaza costos agregados de máquina y setup por los observados en secuencia y agrega reparaciones una sola vez:

\[
M_{seq}=Ingresos-C_{producto}-C_{máquina,DES}-C_{inventario}-C_{setup,DES}-H-C_{reparación,DES},
\qquad Z_{ef}=M_{seq}-P_N.
\]

La oportunidad opcional perdida se informa como diagnóstico y no se resta otra vez. rho es costo/preferencia configurada, no pérdida de margen demostrada. Con rho=0 no hay penalización. Las pruebas verificaron que el correctivo no duplique mantenimiento fijo/reparaciones. No se alteró esa contabilidad.

## Datos y supuestos expresamente identificados

- El Excel da costo agregado de producto y tarifas de máquina, sin conciliación de materias primas, personal, energía y depreciación. La interfaz reconoce el supuesto de independencia y su validación empresarial pendiente. No se inventaron salarios ni materiales adicionales.
- Repetir capacidad de P1 y usar 210 h son supuestos académicos, no calendario observado o capacidad instalada acreditada. La interfaz lo explica; snapshots/reportes conservan la política y período de referencia.
- Mantenimiento, reparaciones, desgaste y setup son configuraciones académicas. No se presentan como predicción entrenada con sensores reales.
- Se añadieron UML de clases/entidades y secuencias de importación y optimización/reproducción porque el docente pidió UML del sistema. La instrucción disponible no enumera más diagramas obligatorios. Véase `docs/UML_OPTIFACTORY_ACTUAL.md`.

## Pruebas ejecutadas

Python local `.venv`, Pyomo 6.10.1, HiGHS 1.15.1, Node 24.22.3 y Next 16.4.6. Dependencias instaladas en entornos ignorados por Git. Para revisar PDFs se instalaron pypdf/PyMuPDF solo en el entorno de validación.

| Validación | Comando / evidencia | Resultado observado |
|---|---|---|
| Backend completo | `python -m pytest apps/backend/tests -q`, PYTHONPATH=apps/backend | 92 aprobadas; 31 advertencias; 1434,84 s |
| Repetición final de optimización, economía y persistencia | `python -m pytest apps/backend/tests/test_reference_deadline.py apps/backend/tests/test_production_optimization.py apps/backend/tests/test_v41_corrections.py -q -p no:cacheprovider` | 25 aprobadas; 1 advertencia; 329,13 s |
| Regresiones cierre/comparabilidad, repetidas al final | `python -m pytest apps/backend/tests/test_reference_deadline.py -q -p no:cacheprovider` | 6 aprobadas en 1,36 s |
| Frontend y simulación finales | `node --experimental-strip-types --test tests/assistant-display.test.mjs tests/factory-simulation.test.mjs`, en apps/web | 22 aprobadas, 0 fallos |
| Build frontend | `node node_modules/next/dist/bin/next build --webpack`, en apps/web | Compilación, TypeScript y generación estática correctas |
| ETL + MILP + DES + persistencia + reportes | `scripts/validate-final-local.py var/imports/final-validation-final` | Data_Short.xlsx completo; succeeded / schedule_feasible |
| Reproducción | `node --experimental-strip-types scripts/verify-final-replay.mjs var/imports/final-validation-final` | 12 meses comprobados; DESPUÉS del mes 12 vacío, producción y duración cero |
| Reportes/API | `python scripts/verify-final-artifacts.py var/imports/final-validation-final` | Excel/PDF coinciden; GET autenticado real coincide; 15 páginas PDF renderizadas |
| Escritorio/móvil | `scripts/validate-final-visual.cjs`, Chrome headless, VALIDATE_WEBGL=1 | 10 comprobaciones, 5 módulos en 1440×1000 y 390×844; sin pageerror ni desbordamiento de página |
| Migración/persistencia estocástica | `test_isolated_alembic_migration_0006_to_0007_and_stochastic_persistence`, dentro de suite | 0006→0007 y lectura/escritura verificadas en SQLite aislada |
| PostgreSQL/cadena completa de migraciones | Sin servidor, cliente ni Docker disponibles | No ejecutado; no se afirma aprobado |

La suite completa pasó después de los cambios de contabilidad/comparabilidad. Tras el ajuste adicional de KPI 3D se repitieron Node, build, corrida integral, reproducción y navegador. Tras aclarar el texto de no equivalencia se repitieron las seis regresiones backend.

Advertencias: `datetime.utcnow()` en python-jose y `ast.NameConstant` en reportlab. Node advierte que analiza TypeScript sin `type: module`; termina con código cero. No se cambiaron dependencias productivas para silenciarlas.

El navegador utiliza fixtures extraídos de la corrida real aislada, evitando solvers simultáneos por módulo. No demuestra por sí solo integración de red frontend/API; las pruebas HTTP de backend y el GET autenticado real aportan esa evidencia parcial. La captura omite el laboratorio auxiliar A/B/C/D, no la comparación principal. Se revisaron visualmente el 3D móvil y las páginas PDF renderizadas. El servidor visual `next start` advierte sobre `output: standalone`: este ensayo no acredita el arranque del contenedor productivo.

## Corrida integral final

ID `ccc97445-6b78-4f3c-9977-844c5cb48f7c`. Escenario 1, QF, flexibilidad 0,1, integrado, predictivo, cambio 7200 s, setup 120 USD. Fuente Data_Short.xlsx. Base SQLite desechable creada desde metadatos, sin migrar PostgreSQL.

| Indicador | Valor |
|---|---:|
| Ingreso DESPUÉS | 1.370.715,96998 USD |
| Costo efectivo DESPUÉS | 1.346.042,56223034 USD |
| M_seq y Z_ef (penalización cero) | 24.673,40774966 USD |
| Z_A | 25.125,08774966 USD |
| Brecha frente a cota | 451,68 USD |
| Residuo del puente económico | 0 USD |
| Residuo máximo de restricciones | 4,54 × 10^-9 |
| Contrato DESPUÉS | 100 % |
| Producción prevista ANTES | 554.150,69 m |
| Terminada al cierre ANTES | 541.210,84 m |
| WIP agregado de cierres ANTES | 12.939,84 m |
| Tardía diagnóstica ANTES | 12.939,84 m |
| Contrato ANTES | 94,21 % |
| Margen ANTES | -165.926,05 USD |
| Diferencia de márgenes | +190.599,46 USD |

El WIP agregado suma observaciones de cierre, no es saldo consolidado de una planta continua. Puede haber diferencias de un centésimo de metro por redondeo.

Banderas: mismo dataset, escenario, evaluador y versión true; secuencia DESPUÉS verificada true; capacidad/lotes/mínimo opcional ANTES true; ventana/contratos ANTES false; comparación equivalente **false**. El mínimo opcional de esta corrida es cero; el caso de mínimo positivo incumplido está cubierto por las regresiones.

El diferencial compara políticas académicas con niveles de servicio distintos. No garantiza ahorro empresarial ni aísla causalmente mantenimiento/SMED. Los escenarios aislados se identifican por separado.

Artefactos en `var/imports/final-validation-final/` (ignorado por Git): `evidence.json`, `replay-evidence.json`, `artifact-evidence.json`, `visual-evidence.json`, capturas 1440/390, `report.xlsx`, `report.pdf` y páginas renderizadas. No compartir `browser-token.json` ni la base SQLite como evidencia pública.

## Archivos modificados o añadidos

- Backend: `apps/backend/app/services/scenario_solver.py`, `apps/backend/app/services/before_after.py`.
- Frontend: `apps/web/app/components/ModelModule.tsx`, `BeforeAfterStochasticModule.tsx`, `FactoryVisualizationModule.tsx`, `factory-3d/SimulationGantt.tsx`, `apps/web/app/globals.css`, `apps/web/app/lib/factory-simulation.ts`, `production-schedule.ts`.
- Pruebas: `apps/backend/tests/test_reference_deadline.py`, `apps/web/tests/factory-simulation.test.mjs`.
- Validadores: `scripts/validate-final-local.py`, `export-visual-fixtures.py`, `validate-final-visual.cjs`, `verify-final-replay.mjs`, `verify-final-artifacts.py`.
- Documentación: `docs/UML_OPTIFACTORY_ACTUAL.md`, este informe y `docs/README.md`.

Se restauró `next-env.d.ts` tras el build para evitar conservar un cambio generado ajeno al alcance. No se modificaron Excel fuente, migraciones, requisitos productivos ni configuración de base operativa.

## Pendientes externos y veredicto

1. Ejecutar cadena completa de Alembic y corrida en PostgreSQL aislado cuando exista servicio/acceso. SQLite 0006→0007 no sustituye esa prueba.
2. Probar Docker, Redis/Celery y arranque productivo como conjunto. La corrida local invocó servicios Python directamente y Node para DES, no un worker distribuido.
3. Obtener desglose empresarial de costos, calendario/capacidad mensual y series reales de fallas/reparaciones para validar supuestos. No se inventó esa información.
4. Confirmar con la rúbrica si exige UML adicional. Se completó lo que puede justificarse con la indicación disponible.

La versión corregida tiene evidencia funcional local y puede pasar a revisión de presentación como caso académico, explicando sus supuestos, la falta de equivalencia del ANTES observado y la ausencia de optimalidad global certificada. No se declara terminado el despliegue ni validada una operación empresarial real.
