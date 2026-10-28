# OptiFactory: observaciones del docente y plan de mejora para Codex

**INFORME TÉCNICO / 27 DE OCTUBRE DE 2026**

*Contexto empresarial · Modelo matemático · Capacidad de fábrica · Costos · Comparación antes/después · Simulaciones · Interfaz explicable*

**Objetivo del documento.** Convertir las observaciones textuales del profesor en requisitos comprobables y priorizados, sin alterar el modelo MILP existente antes de validar los supuestos faltantes.

**Material señalado en el informe original.** Transcripción aportada por el estudiante, `Data_Short.xlsx`, PDF «Empresa de Cables», capturas de los módulos 01–05 y repositorio entregado en `AUDITORIA_OPTIFACTORY.zip`.

**Alcance de la revisión posterior (28/10/2026).** Se contrastaron el Excel, la formulación del código, la documentación y partes de la API y de la navegación; también se consultó la ficha pública del dataset y el resumen bibliográfico del artículo. La transcripción, el PDF y el ZIP no estaban disponibles en el repositorio durante esta revisión: las citas del docente y su interpretación no pudieron verificarse de manera independiente. En la revisión inicial no se ejecutó el optimizador; véase la verificación posterior registrada a continuación.

**Verificación posterior del 28/10/2026.** Se importó el `Data_Short.xlsx` de la raíz en una base SQLite temporal y se resolvió el escenario 1, QF 10 % con descuento 30 %, con SHA-256 `7c8c2367588a328cbb8a90d3f962dcb2c50bbb625ff244e611d2626def482370` mediante HiGHS 1.15.1: objetivo **39,545.28060305**, producción 442,301, demanda contractual 110,878, ventas no contractuales 380,376 y utilización máxima 70.56380952 %. Se añadieron pruebas de regresión de objetivo y factibilidad; el entorno temporal no modifica la base operativa.

**Cambio de capacidad solicitado por el usuario.** El modelo vigente usa para cada máquina las capacidades regular y extraordinaria del primer periodo en todos los periodos. Es una referencia elegida como supuesto de trabajo, no un valor nominal confirmado; el Excel original mantiene sus cifras variables. Con escenario 1 y QF 10 % / descuento 30 %, el nuevo objetivo es **39,534.66288321 USD**, frente a **39,545.28060305 USD** en la versión anterior. Las cifras históricas posteriores se conservan solo como evidencia de esa versión.

**Dictamen central.** El proyecto debe presentarse como un sistema para maximizar el margen operativo total modelado de una fábrica de cables; no simplemente «maximizar unidades vendidas». El resultado vigente para el escenario 1 es $39,534.66 bajo la capacidad constante adoptada; la cifra anterior de $39,545.28 corresponde a la capacidad variable del archivo. El modelo todavía no acredita costos de personal, materia prima desglosada ni setup.

### Tres decisiones inmediatas

- **Explicar antes de calcular:** añadir «Contexto de la fábrica» y «Formulación matemática» antes del optimizador.
- **Demostrar la capacidad:** mostrar consumo de tiempo por producto-máquina y límites regulares/extraordinarios por mes.
- **Demostrar la mejora:** comparar contra un plan de referencia simulado, factible y documentado, no contra una situación histórica inventada.

*Preparado para entregar directamente a una IA de desarrollo, con criterios de aceptación, etapas y archivos concretos.*

---

## 1. Interpretación fiel de las observaciones del profesor

El informe original atribuye las siguientes expresiones a la transcripción del docente y propone acciones técnicas a partir de ellas. La revisión posterior no tuvo acceso a esa transcripción, por lo que debe verificarse tanto la literalidad de las citas como su contexto antes de presentarlas como evidencia.

| Lo expresado por el profesor | Qué significa | Implementación prioritaria |
|---|---|---|
| «Maximizar ventas... ¿qué producto deben vender más?» | Definir qué magnitud exacta se optimiza: unidades, ingresos o beneficio neto de costos. | Etiqueta visible: «Maximizar margen operativo modelado»; explicar diferencia con volumen de ventas. |
| «Precio de venta por la cantidad ... [menos] ... costos» | Ingresos por cantidades vendidas menos costos económicamente pertinentes. | Página con ecuación desarrollada y desglose de ingresos/costos por corrida. |
| «Demanda obligatoria ... y otras opcionales» | Separar compromiso contractual de oportunidad comercial. | Demanda contractual fija y obligatoria; ventas no contractuales como decisión limitada por demanda. |
| «Costo ... máquina ... tiempo extra ... materia prima ... setup ... personal» | Explicitar los costos incluidos, faltantes o integrados en otro parámetro. | Inventario de costos y matriz de disponibilidad; no inventar importes ni sumarlos dos veces. |
| «La capacidad ... no es demanda» | La limitación productiva debe calcularse con recursos disponibles, no inferirse de pedidos. | Capacidad por máquina/mes y carga = unidades × tiempo de proceso; gráfico capacidad vs. uso. |
| «Cuánto tiempo te demoras en hacer el cable A ...» | El consumo de recursos depende del producto y de sus operaciones. | Ficha por cable con tiempos en cada máquina; sustitución numérica de una restricción. |
| «Un sistema que tenga una solución y explicar esa solución» | Debe justificar decisiones, no solo entregar un óptimo o un gráfico. | Resúmenes interpretables, cálculos auditables, comparación y conclusiones reproducibles. |

**Precisión:** La cantidad de máquinas no cambia entre periodos. La disponibilidad podría variar por causas operativas, pero el archivo no las explica; por decisión del usuario, el modelo ahora usa capacidad constante por máquina. Los registros variables de origen se conservan como trazabilidad.

## 2. Definición del problema y alcance comprobado

### Objetivo empresarial a presentar

Maximizar el margen operativo total modelado de la producción y comercialización de cables eléctricos A–E, durante 12 meses, cumpliendo pedidos contractuales y seleccionando ventas adicionales bajo límites de producción, capacidad regular/extra y lotes mínimos.

**Pregunta del proyecto:** ¿Cuánto producir y vender de cada cable por mes y mercado para obtener el mayor margen posible, sin superar las capacidades y cumpliendo los contratos?

El caso es académico: el dataset de Daniel Filipe Pereira representa una familia de cables eléctricos y no identifica un nombre comercial ni valores históricos auditados de una planta específica. No afirmar que el optimizador ya generó utilidades reales para una empresa.

### Qué contiene el conjunto publicado

| Dato verificable | Escala del proyecto | Implicación |
|---|---|---|
| Productos | 5 (A, B, C, D, E) | Las decisiones de producción se indexan por producto. |
| Maquinaria | 14 equipos y 32 relaciones producto-máquina | La carga depende del tiempo de cada operación. |
| Horizonte | 12 períodos mensuales | El plan es mensual, no secuencia horaria de lotes. |
| Mercados / cliente | 2 mercados no contractuales / 1 cliente contractual | Prioridades y precios de venta distintos. |
| Escenarios | 6 de demanda | Se resuelve uno por vez en el modelo actual. |
| Datos económicos | Precios, costo de producto, máquina/extra e inventario | No hay desglose explícito de materiales, personal o setup fijo. |

**Términos a evitar:** No llamar al resultado «utilidad neta real», al tiempo de proceso «horas» sin confirmar la unidad, ni a la simulación 3D «reconstrucción física exacta».

## 3. Pantallas nuevas y nueva arquitectura de navegación

Organizar el recorrido para que un jurado sin conocimiento del código pueda responder: qué sucede, qué se decide, qué ecuaciones se usan, qué se obtuvo y por qué mejora.

| Sección pública | Contenido esencial | Módulos existentes relacionados |
|---|---|---|
| 00 · Inicio | Resumen, explicación del propósito, estado del dataset y botón «Comenzar análisis». | Nueva portada. |
| 01 · Contexto de la fábrica | Caso de estudio, problemática, productos, mercados, recursos, proceso, objetivo empresarial y procedencia de datos. | M02, M03 y resumen económico. |
| 02 · Datos y diagnóstico | ETL como vista técnica; productos/rutas, demanda/contratos y costos con explicaciones sencillas. | M01 a M04. |
| 03 · Modelo matemático | Conjuntos, parámetros, variables, objetivo completo, restricciones, supuestos y fuente por parámetro. | Nuevo apartado dinámico basado en M05. |
| 04 · Optimizar | Escenario y condición contractual, ejecución de HiGHS, estado, decisiones, objetivo y verificaciones. | M05. |
| 05 · Antes y después | Política convencional simulada factible vs. plan optimizado; diferencia absoluta y relativa. | Nuevo módulo comparativo. |
| 06 · Simulaciones | Comparar escenarios; cambios auditables de capacidades, precios y costos; visual 3D aclaratoria. | M08 disponible para factores uniformes; M09 como vista ilustrativa. |
| 07 · Resultados y reportes | Resultado por producto, máquina y período, utilización y holgura, ecuaciones sustituidas, PDF/Excel. | M06 y M07 disponibles; M10 disponible con exportación PDF/Excel. |

**Estado actual:** M06 y M07 están disponibles. M08 permite experimentos uniformes de capacidad, precios y costos; M09 muestra una vista ilustrativa en perspectiva y M10 exporta PDF/Excel. Las funciones más detalladas siguen sujetas a los datos disponibles.

**Diseño de interfaz:** Mostrar primero tarjetas y conclusiones en español claro; dejar fórmulas completas, tablas crudas, logs y resultados por variable en pestañas «Ver detalle». Incorporar glosario y ayuda contextual.

## 4. Contenido propuesto: página «Contexto de la fábrica»

### Texto introductorio listo para la interfaz

> OptiFactory analiza una fábrica de cables eléctricos que elabora cinco tipos de productos. Durante un horizonte de doce meses, debe cumplir pedidos contractuales y decidir cuáles demandas comerciales adicionales atender, según los precios, costos, inventarios y capacidad de catorce máquinas. Cada tipo de cable requiere una combinación específica de operaciones y tiempos de proceso.

> El problema consiste en determinar cuánto producir y vender de cada cable en cada mes para maximizar el margen operativo modelado. Una producción mayor no siempre produce una mayor ganancia: consume capacidad y genera costos. OptiFactory propone cantidades óptimas y explica los límites que sustentan la recomendación.

### Elementos visuales recomendados

- **Mapa de proceso:** datos de ventas → decisión contractual/opcional → fabricación por máquinas → inventario → venta → resultado económico. No representar órdenes físicas inexistentes.
- **Fichas-resumen:** 5 productos, 14 máquinas, 12 meses, 2 mercados, 1 cliente, 6 escenarios, con enlaces al Excel original.
- **Problema / decisión / objetivo / restricciones:** cuatro tarjetas breves con accesos a la formulación matemática.
- **Fuente y límites:** Mendeley Data, DOI, licencia CC BY 4.0, carácter académico, moneda USD por supuesto del proyecto y unidades de tiempo sin confirmación.
- **Flujo guiado:** «Ver datos» → «Ver el modelo» → «Optimizar» → «Comparar» → «Explicar resultado».

## 5. Formulación matemática que DEBE mostrarse en la web

La siguiente formulación corresponde al código revisado en `apps/backend/app/services/production_optimization.py`. Mostrarla como **«Modelo actual implementado»**, no como formulación hipotética.

### Conjuntos e índices

| Notación | Definición |
|---|---|
| $p\in P$ | Producto A, B, C, D, E. |
| $t\in T$ | Mes del horizonte (1 a 12). |
| $m\in M$ | Máquina (14 equipos). |
| $(p,n,t)\in NC$ | Producto, mercado no contractual y período con demanda disponible. |

### Variables de decisión: con significado, unidades y dominio

| Variable | Qué determina | Dominio |
|---|---|---|
| $x_{pt}$ | Cantidad a producir del cable $p$ durante el mes $t$. | Continua $\geq 0$ |
| $I_{pt}$ | Cantidad en inventario al cerrar el mes $t$. | Continua $\geq 0$ |
| $q_{pnt}$ | Cantidad que se acepta vender al mercado $n$ en el mes $t$. | Continua $\geq 0$ |
| $r_{mt}$ | Tiempo regular utilizado de la máquina $m$ en $t$. | Continua $\geq 0$ |
| $o_{mt}$ | Tiempo extraordinario utilizado de la máquina $m$ en $t$. | Continua $\geq 0$ |
| $y_{pt}$ | Indica si se activa el lote de producción $p$ en $t$. | Binaria $\{0,1\}$ |

### Parámetros y procedencia

| Símbolo | Procedencia / significado |
|---|---|
| $d^C_{pt}$ | Demanda contractual seleccionada del escenario; cumplimiento obligatorio. |
| $d^N_{pnt}$ | Límite de demanda no contractual. |
| $\pi^C_{pt}$ | Precio base contractual × (1 − descuento QF elegido). |
| $\pi^N_{pnt}$ | Precio de venta no contractual por producto, mercado y período. |
| $c_p$, $L_p$, $I^0_p$ | Costo unitario, tamaño de lote mínimo, inventario de partida de `Operations`. |
| $a_{pm}$ | Tiempo de proceso por unidad del cable $p$ en máquina $m$. |
| $R_{mt}$, $O_{mt}$ | Capacidad regular y extraordinaria, disponible por máquina y mes. |
| $g_m$, $\delta_m$, $h$ | Costo de máquina, recargo relativo extra y costo de inventario. |

### Función objetivo actual: maximización del margen operativo modelado

$$
\begin{aligned}
\max Z={}&\sum_{p,t}d^C_{pt}\pi^C_{pt}
+\sum_{p,n,t}q_{pnt}\pi^N_{pnt}\\
&-\sum_{p,t}c_px_{pt}
-\sum_{m,t}g_mr_{mt}\\
&-\sum_{m,t}g_m(1+\delta_m)o_{mt}
-\sum_{p,t}hI_{pt}.
\end{aligned}
$$

**Lectura:** ingresos obligatorios + ingresos opcionales − costo unitario de producto − costo de máquina regular − costo de tiempo extra − inventario. Los ingresos obligatorios son constantes en una ejecución porque el contrato se satisface íntegramente; las ventas opcionales sí son decisiones.

**No confundir:** «Maximizar ventas en unidades» es distinto de «maximizar ingresos» y de «maximizar margen». El modelo actual maximiza el tercer concepto.

## 6. Todas las restricciones vigentes y su explicación empresarial

| Restricción | Expresión simplificada / propósito |
|---|---|
| Balance de inventario | $I_{p,t-1}+x_{pt}=d^C_{pt}+\sum_n q_{pnt}+I_{pt}$; en $t=1$ se usa $I^0_p$. Garantiza consistencia del flujo. |
| Demanda opcional | $0\leq q_{pnt}\leq d^N_{pnt}$. No vende más que la demanda disponible; puede rechazar parte. |
| Lote mínimo | $x_{pt}\geq L_p y_{pt}$. Si se produce, se inicia al menos el tamaño mínimo. |
| Activación y cota superior | $x_{pt}\leq U_{pt}y_{pt}$, con $U$ derivado de la capacidad de las máquinas requeridas. |
| Carga por máquina | $\sum_p a_{pm}x_{pt}=r_{mt}+o_{mt}$. Producción consume tiempo de proceso. |
| Capacidad regular | $0\leq r_{mt}\leq R_{mt}$. |
| Capacidad extraordinaria | $0\leq o_{mt}\leq O_{mt}$. |
| Dominios | $x$, $I$, $q$, $r$, $o$ no negativas; $y$ binaria. |

### Lo que NO existe y no debe afirmarse

No hay una restricción de presupuesto monetario independiente; no hay cantidad de cobre/aislamiento, personal, horarios por turno, costo fijo de setup, secuencia de operaciones, capacidad física de almacén, stock terminal obligatorio ni optimización probabilística integrada. Incorporarlas requiere fuentes justificadas y modificación del modelo; no están implícitas en las pantallas de catálogo.

### Flexibilidad QF e inventario final: por validar

- **QF:** el valor 10% selecciona un descuento del 30% pero no altera la cantidad contractual. Revisar si esto representa fielmente el contrato de flexibilidad cuantitativa de la fuente.
- **`Initial_end_stock`:** se interpreta únicamente como inventario inicial. Confirmar documentalmente si corresponde exigir inventario terminal antes de añadir la restricción.
- **Integridad:** cantidades continuas actualmente; analizar si los cables se miden en unidades divisibles, metros o lotes físicos antes de imponer enteros.

## 7. Capacidad constante y datos de origen

El profesor insiste en diferenciar capacidad de demanda. La capacidad productiva depende de los recursos; la demanda depende de clientes/mercados. OptiFactory utiliza tiempos por producto-máquina y una capacidad constante por máquina obtenida del primer periodo; debe mostrar que este criterio es un supuesto de trabajo.

| Dato de Operations | Ejemplo verificable | Lectura correcta |
|---|---:|---|
| Capacidad regular, máquina 316, mes 1 | 529,200 | Disponibilidad regular reportada para ese mes. |
| Capacidad regular, máquina 316, mes 8 | 302,400 | Disponibilidad distinta en otro mes; no significa otra máquina. |
| Tiempo del cable A en máquina 316 | 5.112 | Carga generada por unidad del producto A en esa máquina. |

**Ejemplo de la ecuación que debe mostrar el sistema al seleccionar una máquina y mes:**

$$
\sum_{p:(p,m)\in PM}a_{pm}x_{pt}=r_{mt}+o_{mt}\leq R_{mt}+O_{mt}
$$

**Interfaz recomendada:** selector máquina + mes, tabla de cables que pasan por esa máquina, tiempo unitario, cantidad producida, carga total, capacidad regular, tiempo extraordinario y porcentaje utilizado. Permitir desplegar la suma sustituida con números del escenario elegido.

**Interpretación de utilización:** Identificar la máquina y el período de mayor uso y mostrar la holgura. Una utilización alta no demuestra por sí sola que aumentar capacidad mejore el margen; para sostener esa conclusión se requiere un análisis adicional, por ejemplo resolver de nuevo con un cambio controlado de capacidad. Definir el porcentaje como uso regular más extraordinario dividido entre capacidad regular más extraordinaria y distinguirlo de la utilización regular.

**Punto a investigar:** La capacidad «nominal instalada» podría ser estable, mientras los tiempos disponibles por mes cambian por calendario/turnos/paradas. El Excel aporta disponibilidad regular/extra mensual y no explica la causa física de sus variaciones. La regla vigente usa el primer periodo como referencia constante elegida para el modelo y conserva los valores originales; debe confirmarse si esa referencia representa la planta que se quiere estudiar.

## 8. Costos que pide el profesor: inventario y brechas de información

| Costo | Estado en el MILP actual | Acción |
|---|---|---|
| Producto / producción | Incluido: $c_p x_{pt}$. | Verificar si ya contiene materia prima, personal u otros indirectos. |
| Uso regular de máquina | Incluido: $g_m r_{mt}$. | Explicar unidad/costo por capacidad usada, no confundir con depreciación total. |
| Uso extraordinario | Incluido: $g_m(1+\delta_m)o_{mt}$. | Mostrar recargo con un ejemplo numérico. |
| Inventario | Incluido: $hI_{pt}$. | Explicar costo por existencias de cierre de período. |
| Materia prima desglosada | No hay cantidades/tarifas independientes de cobre u otros insumos. | No añadir costo nuevo sin fuente o sin evitar doble conteo. |
| Setup fijo | Hay variable binaria y de lote, pero no tarifa monetaria fija por activación. | Si existe tarifa fundada, añadir $\sum F_p y_{pt}$ y documentar. |
| Personal | No hay plantilla, turnos, salarios ni horas por operador. | Requiere datos nuevos y posible capacidad de mano de obra. |

### Decisión de alcance acordada con el usuario

La moneda de trabajo será el dólar estadounidense (USD). El archivo fuente no especifica moneda: se interpretan sus cifras en USD sin conversión, por decisión del proyecto.

Para el alcance actual se conserva el modelo sin variables independientes de personal ni costos o tiempos separados de preparación. Esto no supone que la fábrica opere sin trabajadores o sin preparaciones, ni prueba que esos costos ya estén incluidos en el costo de producto. Los gastos fijos iguales entre planes pueden excluirse sin cambiar su orden de preferencia, aunque sí cambian la utilidad total; costos o limitaciones variables de personal y preparación podrían cambiar la decisión. Si el docente exige incorporarlos, se necesitarán datos y una extensión justificada.

### Si el profesor exige los tres costos faltantes

Plantear una **extensión del modelo, condicionada a datos** y sin mezclarla con el resultado de referencia documentado: añadir materiales mediante coeficientes de consumo por producto e insumo, setup como costo fijo ligado a una activación binaria, y personal mediante dotación/horas y costo salarial. Documentar fuente, unidad, período y evitar incluirlos de nuevo si ya están en $c_p$.

- **Fase A (sin datos):** mostrar «Costo incluido / costo sin desglose / costo no disponible»; documentar el cambio desde $39,545.28 (modelo anterior) a $39,534.66 (capacidad constante) con las mismas entradas restantes.
- **Fase B (con nuevos datos autorizados):** definir variables y restricciones adicionales, resolver, documentar nuevos resultados, comparar dos versiones de modelo y nunca presentar datos supuestos como reales.

## 9. Comparación antes/después: demostrar el beneficio sin inventarlo

El docente pide explicar que «con nuestro sistema ... van a ganar más». Para justificarlo científicamente se necesita un plan de referencia factible, computado con los mismos datos y restricciones. La cifra vigente de $39,534.66 corresponde al resultado del escenario 1 con capacidad constante: no hay una ganancia incremental calculable sin una referencia.

**Estado de implementación (28/10/2026):** se implementó la referencia simulada de solo contratos, vinculada a la corrida optimizada y a sus coeficientes efectivos, con comprobación de factibilidad y comparación de márgenes. El panel de optimización permite reconstruir balances y cargas por producto, máquina y período. Se añadieron simulaciones por factores uniformes, exportaciones PDF/Excel y una vista en perspectiva ilustrativa. La referencia de prioridad operativa y una simulación física detallada permanecen pendientes.

En una prueba aislada con el Excel de referencia, escenario 1 y capacidad constante, la referencia de solo contratos obtuvo un margen modelado de **−118,617.65** y el plan optimizado **39,534.66**: diferencia absoluta de **158,152.31**. No se calcula porcentaje relativo porque el margen de referencia es negativo. Estas cifras comparan políticas simuladas, no resultados históricos.

### Dos alternativas defendibles de plan de referencia

- **Referencia básica:** plan «solo pedidos contractuales», sin ventas opcionales, usando un problema factible que minimice sus costos. Mide la diferencia frente a una política que renuncia a las ventas opcionales; no representa necesariamente una operación comercial habitual ni «cómo operaba históricamente la fábrica».
- **Referencia operativa recomendada para la exposición:** política explícita de prioridad mensual (primero contratos; luego mercados según una regla documentada de precio o prioridad), generando una solución factible bajo lotes, capacidad e inventarios. Esta referencia puede resultar más representativa que la anterior, pero sigue siendo simulada y no demuestra una mejora histórica. Si es infactible, corregir o informar; jamás presentar un plan inviable como comparación.

### Diseño de la comparación

| Indicador | Plan de referencia | Plan optimizado |
|---|---|---|
| Margen operativo modelado | Calcular, no inventar | $39,534.66 (escenario 1 con capacidad constante) |
| Producción total | Calcular | 442,301 (escenario 1 actual) |
| Ventas contractuales | Obligatorias (mismo escenario) | 110,878 (escenario 1 actual) |
| Ventas no contractuales | Dependiendo de la política de referencia | 380,376 (escenario 1 actual) |
| Utilización máxima de máquina | Calcular bajo misma definición | 70.56% (escenario 1 actual) |
| Inventarios finales y costos | Calcular | Derivar de las tablas de corrida |

**Comprobación del balance agregado:** Las cifras de la tabla suman 491,254 en ventas (110,878 + 380,376), frente a 442,301 producidos. La diferencia de 48,953 coincide con la suma del inventario inicial de los cinco productos en el Excel. Esto es compatible con consumir existencias iniciales, pero no verifica por sí solo la corrida: deben recuperarse las cifras sin redondear y comprobar que inventario inicial + producción = ventas + inventario final. Las cantidades de producción y ventas de esta tabla fueron reproducidas en la ejecución temporal; debe verificarse su correspondencia con cualquier ejecución guardada que se presente.

**Mejora absoluta** = margen optimizado − margen de referencia.

**Mejora relativa (%)** = (margen optimizado − margen base) / margen base × 100 solo si el denominador es positivo y su interpretación resulta válida; con margen cero/negativo, mostrar diferencia absoluta y advertencia.

**Comparabilidad:** La misma versión de dataset, escenario, contrato, período, unidades y supuestos económicos deben aplicarse a ambos planes. Archivar ambos `run_id`, reglas del plan base y fecha.

## 10. Simulaciones, cálculos y explicaciones que se deben implementar

### Escenarios cuantificables

| Prueba | Qué se puede cambiar | Qué se debe recalcular y mostrar |
|---|---|---|
| Demanda | Escenario 1...6 del Excel. | Producción, ventas opcionales, margen, inventario y uso de máquinas. |
| Contrato QF | Fila QF, flexibilidad/descuento de la fuente. | Margen e ingresos contractuales; advertir semántica pendiente de flexibilidad. |
| Capacidad | Disponibilidad regular/extra en experimento versionado. | Factibilidad, carga, costos, margen y máquina más utilizada; evaluar el efecto de ampliar capacidad mediante una nueva corrida. |
| Costos/precios | Parámetros autorizados en una copia del escenario. | Efecto sobre decisiones y sensibilidad económica. |

Cada simulación debe guardar una instantánea inmutable de los coeficientes efectivos o una referencia inmutable y verificable al dataset, junto con sus modificaciones, hash del archivo, versión del código y modelo, versión y opciones del solver, escenario y contrato. Debe mostrar el estado del solver y mantener resultados vinculados a su `run_id`; ninguna gráfica debe usar el resultado de otra corrida. Las ejecuciones nuevas guardan los coeficientes efectivos, sus huellas, el hash del código y las versiones y opciones del solver. Las ejecuciones anteriores no contienen esos datos completos y deben repetirse para poder compararlas. Los experimentos editables parten de esa instantánea, registran factores y conservan la huella de sus propios coeficientes.

### Panel de explicación «¿Cómo se calcula?»

- Fórmula de ingreso contractual y opcional, con sustitución numérica del producto y período seleccionados.
- Desglose de costo de producto, máquina regular, máquina extra e inventario, con unidades y procedencia de cada coeficiente.
- Comprobación del balance de inventario por cable y mes; mostrar lado izquierdo, derecho y residuo.
- Restricción de tiempo por máquina, incluyendo consumo de cada producto, capacidad y holgura.
- Estado de solución, versión de Pyomo/HiGHS, gap, tolerancia, tiempo de ejecución, número de variables/restricciones y resultados de validación.
- Interpretación empresarial del resultado: «se atienden X unidades contractuales y Y opcionales; la máquina Z tiene la mayor ocupación»; generado desde cifras, sin frases inventadas.

### Simulación 3D: lugar adecuado

Usarla como visualización pedagógica de rutas, productos y nivel agregado de uso por máquina; no afirmar tiempos de paso, colas o eficiencia real de planta si no existen datos suficientes para simulación de eventos discretos.

## 11. Propuesta de experiencia para la exposición oral

| Paso | Lo que el jurado debería ver | Mensaje a explicar |
|---|---|---|
| 1. Contexto | Tarjetas y diagrama general de la planta. | Qué se produce y qué limitaciones existen. |
| 2. Problema | Demanda contractual frente a opcional. | Qué se debe cumplir y qué se puede elegir. |
| 3. Formulación | Variables, objetivo, ecuaciones, dominios. | Qué optimiza exactamente el sistema. |
| 4. Datos | Precios, tiempos y capacidades por fuente. | De dónde salen los coeficientes. |
| 5. Ejecutar | Escenario/contrato; HiGHS, estado y resultado. | Cómo se obtiene una solución numérica. |
| 6. Validar | Cálculos sustituidos de inventario y máquina. | Por qué la solución cumple restricciones. |
| 7. Comparar | Tabla antes/después, diferencias y supuestos. | Qué mejora la decisión y cuánto. |
| 8. Simular | Escenario alternativo y nuevas decisiones. | Qué cambia ante otra demanda o capacidad. |

**Regla de diseño:** Cada vista debe responder una pregunta en lenguaje natural: ¿qué está pasando?, ¿qué elegimos?, ¿qué calculamos?, ¿por qué es factible?, ¿qué mejoró?

## 12. Plan técnico para Codex: implementación por fases

| Fase | Tareas concretas | Criterios de aceptación |
|---|---|---|
| P0 · Validar | Revisar semántica de costos, QF, `Initial_end_stock`, unidades y reproducibilidad; atender la falta de autenticación observada en rutas de API. | Supuestos y decisiones pendientes documentados; pruebas de acceso y de regresión con referencia reproducida. |
| P1 · Contexto / UX | Inicio, Contexto, estructura de navegación guiada, glosario y fuente. | Cualquiera identifica problema, entradas, objetivo y salida en menos de 2 minutos. |
| P2 · Modelo explicable | Modelo matemático dinámico, ecuaciones y restricción sustituida; desglose económico por corrida. | Todas las sumatorias corresponden al código, con datos del dataset/`run_id`. |
| P3 · Referencia / comparación | Plan base factible, ejecución versionada, comparador KPI y reglas transparentes. | Resultados y mejora replicables con mismo escenario y parámetros. |
| P4 · Simulador / reportes | Escenarios con snapshots, sensibilidad, dashboard, exportaciones PDF/Excel. | Sin mezcla de corridas; informes incluyen fuentes y supuestos. |
| P5 · 3D | Visual didáctica de rutas y saturación, claramente ilustrativa. | No se muestra una animación ficticia como registro histórico. |

### Archivos y zonas de código donde comenzar

- `apps/backend/app/services/production_optimization.py`: formulación Pyomo, parámetros, resultado y desglose.
- `apps/backend/app/services/production_resources.py`: catálogo y tiempos.
- `apps/backend/app/services/economic_analysis.py`: márgenes descriptivos.
- `apps/backend/app/services/machinery_planning.py`: capacidades y utilización.
- `apps/backend/app/services/inventory.py`: balances.
- `apps/web/app/lib/modules.ts` y `apps/web/app/page.tsx`: navegación; componentes del módulo 05 y pantallas planificadas: presentación.

### Pruebas de regresión obligatorias

- Escenario 1 + QF 10% / descuento 30% y capacidad constante: objetivo **39,534.66288321**, con tolerancia absoluta de 0.01. La referencia anterior, con capacidad variable, fue **39,545.28060305** y no debe confundirse con el modelo vigente.
- Reconciliación de sumas de ingresos y costos con el resultado, sin redondeos de presentación dentro del solver.
- Cero violaciones relevantes de balances, cotas de venta y límites regular/extra; gap/residuo registrados.
- Seguridad: Se incorporó autenticación JWT a las rutas de los módulos y pruebas para acceso sin token, token inválido y token válido. La política implementada permite a `viewer` consultar y exportar; solo `admin` puede importar o activar datasets e iniciar cálculos. Verificar además la configuración efectiva del despliegue.
- Referencias y escenario/contrato/versiones consistentes entre M05, maquinaria, inventarios, simulaciones y reportes.
- No introducir variables de personal, materia prima o setup fijo sin trazabilidad de datos y control de doble conteo.

## 13. Instrucción de ejecución que debe seguir Codex

**Modo de trabajo requerido:** 1) realizar diagnóstico y plan de archivos; 2) crear pruebas de no regresión y validación; 3) implementar por fases P1/P2 antes de P3/P4/P5; 4) informar cada cambio y su efecto económico; 5) no reemplazar el modelo actual de forma silenciosa.

> Revisa el código real del repositorio, reproduce y conserva la referencia documentada del MILP actual y crea pantallas de Contexto, Formulación matemática y Explicación de resultados basadas en fuentes y parámetros reales. No agregues cifras de materias primas, personal ni setup sin fuente. Implementa una comparación de dos planes factibles, con hipótesis visibles, y después módulos de escenarios y reportes. Añade pruebas, evidencia de factibilidad y seguridad de rutas. Documenta toda diferencia frente a la versión vigente.

### Entregables mínimos que Codex debe entregar

- Nuevas rutas/páginas y navegación coherente; capturas o vistas de prueba.
- Modelo matemático visible que refleje ecuaciones reales del backend; cuadro de parámetros y fuentes.
- Comparador con una referencia definida, validación de factibilidad y métricas reconstruidas.
- Pruebas automatizadas y reporte de cambios de objetivo; no renombrar como utilidad neta sin justificación.
- Registro de supuestos y lista de datos faltantes que solo el profesor o una fuente externa pueden aportar.

## 14. Fuentes, advertencias y veredicto

**Fuentes citadas por el informe original (véase el alcance de la revisión al inicio):** transcripción aportada por el usuario el 27/10/2026; `Data_Short.xlsx` (`Sets`, `Operations`, `Sales`); `Empresa de Cables.pdf`; `AUDITORIA_OPTIFACTORY.zip` (incluye código, informe de auditoría y reproducibilidad).

**Fuente pública del dataset:** https://data.mendeley.com/datasets/ggfv832bgs/1 · DOI: 10.17632/ggfv832bgs.1 · autor: Daniel Filipe Pereira (2023).

**Publicación relacionada:** Pereira, Oliveira y Carravilla (2023), *Design of a sales plan in a hybrid contractual and non-contractual context in a setting of limited capacity: A robust approach*, *International Journal of Production Economics*. https://ideas.repec.org/a/eee/proeco/v260y2023ics0925527323000993.html

**Lectura metodológica:** el artículo plantea una aproximación robusta basada en escenarios. OptiFactory implementa actualmente un MILP determinístico separado para cada escenario; no presentarlo como el modelo robusto completo.

**Resultados negativos:** Maximizar el margen modelado no garantiza que sea positivo. La documentación del proyecto registra márgenes negativos en los escenarios 2 y 4; el resultado es el mejor que el solver encuentra bajo las restricciones y supuestos aplicados, sujeto a sus tolerancias.

**Veredicto:** conservar la maximización del margen operativo modelado; priorizar una pantalla de contexto, la formulación matemática comprobable y una comparación de planes factibles. La observación más seria del docente es económica y explicativa: no basta con obtener un número óptimo; hay que demostrar qué decisión representa, qué costos se incluyen y cómo las restricciones la sustentan.

**Pendientes de información:** confirmar composición del costo de producto, interpretación de la flexibilidad QF, inventario terminal y datos de materias primas. Personal y setup permanecen fuera del desglose independiente para el alcance actual; revisar con el docente si deben incorporarse y, de ser así, solicitar datos sustentados. Estos puntos son decisiones de modelado; no deben resolverse inventando información.

---

*Caso académico de fábrica de cables | Auditoría y especificación funcional. Conversión íntegra del informe PDF a Markdown, con tablas y ecuaciones editables.*
