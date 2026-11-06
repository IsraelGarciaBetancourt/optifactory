# Plan de implementación del simulador 3D low poly

**Proyecto:** OptiFactory  
**Estado:** primera versión implementada; este documento conserva la propuesta y posibles mejoras.  
**Referencia visual:** imagen de Three.js Journey aportada por el usuario en esta conversación.  
**Dirección aprobada:** maqueta de fábrica colorida, suave y sencilla; máquinas reconocibles por silueta, color y etiqueta, sin modelado industrial detallado.

## 1. Resultado que se quiere obtener

Una fábrica 3D navegable dentro del módulo 09 de OptiFactory, con aspecto de diorama: piso elevado, paredes parciales, máquinas de formas simples, bobinas de cable y algunas estanterías. La cámara comienza en una vista isométrica y permite explorar la planta, seleccionar máquinas y reproducir los doce períodos de una corrida.

La calidad visual debe venir de la composición, los materiales, la iluminación y las transiciones. El usuario debe reconocer de inmediato que está viendo una fábrica de cables y poder relacionar cada equipo con sus cifras de producción y utilización.

El módulo conservará los selectores de ejecución, producto y período, reemplazando las tarjetas actuales en perspectiva CSS por una escena WebGL real. La producción y las cifras seguirán procediendo de las ejecuciones guardadas del optimizador.

## 2. Dirección artística

### Composición de la maqueta

- Plataforma rectangular con grosor visible y esquinas suavizadas.
- Dos paredes bajas o parciales que formen una esquina; techo abierto para ver la escena completa.
- Pasillos despejados y separación suficiente entre equipos para seleccionar cada uno.
- Máquinas repartidas en pequeños grupos visuales, evitando una cuadrícula de bloques idénticos.
- Bobinas y carretes como elementos que identifiquen la fabricación de cables.
- Zona de almacenamiento y zona de salida, señaladas como elementos ilustrativos cuando no haya asignación física en los datos.
- Decoración limitada: luminarias, señales, una mesa de control y estanterías. Su función es dar escala y ambiente.

La disposición será estable: cambiar de período, producto o corrida no moverá físicamente las máquinas. Las posiciones serán propias de la maqueta, sin atribuirlas a un plano real del dataset.

### Formas y materiales

Usar cajas redondeadas, cilindros de pocos segmentos, carretes y rodillos. Mantener una silueta clara con pocos componentes, bordes suaves, materiales mate y detalles de tamaño suficiente para ser visibles desde la cámara general. Las etiquetas identificarán cada equipo mediante su código real.

El estilo se inspira en la luz, las proporciones y la sencillez de la imagen aportada. La composición y los objetos de OptiFactory serán propios.

### Paleta inicial propuesta

| Uso | Color propuesto |
|---|---|
| Fondo | Lavanda muy claro `#EAE5F3` |
| Paredes | Crema `#F4EFE6` |
| Suelo | Gris cálido `#DCDDD7` |
| Máquinas, familia visual 1 | Turquesa `#66C8BF` |
| Máquinas, familia visual 2 | Coral `#EE9677` |
| Máquinas, familia visual 3 | Lavanda `#A999D6` |
| Máquinas, familia visual 4 | Mostaza suave `#E7BF69` |
| Texto y códigos | Azul oscuro `#26364D` |
| Selección | Aro azul `#426BD9` |

El color de identidad de una máquina permanecerá estable. Su utilización se mostrará en una barra o indicador independiente, con porcentaje y leyenda, para que el tipo de equipo y su carga no compitan por el mismo color.

### Iluminación y cámara

- Luz ambiental suave y una luz principal cálida desde arriba y un lateral.
- Sombras suaves que apoyen las máquinas sobre el suelo.
- Cámara ortográfica inicial en tres cuartos, con encuadre automático de la maqueta.
- Órbita limitada para evitar atravesar el piso o perder la planta de vista.
- Zoom con límites y botón «Vista general».
- Sin movimiento automático continuo de cámara por defecto; los cambios de enfoque usarán transiciones cortas.

Primero se ajustarán composición, exposición y sombras. Los efectos adicionales solo se incorporarán si aportan una mejora visible y caben en el presupuesto de rendimiento.

## 3. Qué representa cada elemento

| Elemento | Procedencia | Tratamiento |
|---|---|---|
| Código y cantidad de máquinas | Catálogo del dataset | Datos reales del caso. |
| Productos asociados y tiempos de proceso | Relaciones producto–máquina | Resaltado y ficha de detalle. |
| Etapas y orden por producto | Rutas de etapas | Secuencia textual fuera de la escena. |
| Capacidad y uso regular/extraordinario | Plan de la corrida seleccionada | Valores y unidades de esa ejecución. |
| Utilización | Plan máquina–período | Indicador y porcentaje; no velocidad de producción. |
| Tipo físico de máquina | No confirmado actualmente por el catálogo | Alias ilustrativo o «Equipo 316» hasta contar con respaldo. |
| Posición, dimensiones y distancias | Diseño de la maqueta | Ilustrativas. |
| Giro de rodillos o carretes | Animación de presentación | Movimiento ilustrativo, sin escala temporal física. |
| Tiempo de reproducción de cada mes | Control de la interfaz | Duración visual, independiente del tiempo productivo. |

La selección de un producto resaltará sus máquinas asociadas. No se dibujará una ruta ordenada entre máquinas a partir de esa asociación: el catálogo actual no proporciona ese orden. Las rutas de etapas sí podrán mostrarse en el panel, respetando los datos disponibles.

## 4. Catálogo visual de máquinas

Construir una pequeña biblioteca de piezas reutilizables. Estos son diseños visuales propuestos, no asignaciones ya verificadas a los códigos del Excel:

| Arquetipo visual | Geometría mínima que lo hace reconocible |
|---|---|
| Rodillos / arrastre | Base, dos o tres rodillos y cubierta lateral. |
| Extrusión ilustrativa | Cuerpo alargado, tolva y salida circular. |
| Bobinado | Bastidor, eje y carrete grande. |
| Trenzado ilustrativo | Base circular y varias bobinas pequeñas. |
| Inspección / control | Cabina baja, arco y pantalla. |
| Equipo genérico | Carcasa redondeada, panel y código. |

Hasta confirmar nombres de maquinaria, usar «Equipo 316» y una ficha que identifique el diseño como ilustrativo. La correspondencia entre código y arquetipo se guardará en un manifiesto visual explícito. No se deducirá el tipo de máquina a partir del número de código, el producto o el tiempo de proceso.

La primera entrega puede utilizar equipos genéricos diferenciados por proporciones, color y etiqueta. La sustitución por un arquetipo especializado debe ser sencilla y conservar el código, los datos y los eventos de selección.

## 5. Interfaz e interacciones

### Distribución de pantalla

- Cabecera compacta con título, corrida y escenario.
- Barra de controles con producto, período y botón de reproducción.
- Escena como área principal, ocupando la mayor parte del módulo.
- Panel lateral con la máquina seleccionada y sus cifras.
- Leyenda discreta y nota «Distribución y movimiento ilustrativos».
- En pantallas pequeñas, el panel pasa debajo de la escena o a una ficha desplegable.

### Interacciones iniciales

1. Al abrir, encuadrar todas las máquinas de la corrida o del catálogo elegido.
2. Al pasar sobre una máquina, resaltar suavemente su base y mostrar su código.
3. Al hacer clic o tocarla, seleccionarla y abrir su detalle.
4. Al elegir un producto, resaltar sus máquinas asociadas y reducir la intensidad de las demás.
5. Al cambiar el período, actualizar cifras e indicadores conservando las posiciones.
6. Al pulsar «Reproducir», recorrer los períodos a un ritmo visual configurable y mostrar el mes activo.
7. Al pulsar «Pausar», detener la reproducción y las animaciones opcionales.
8. Al pulsar «Vista general», recuperar el encuadre inicial.

Las etiquetas permanentes mostrarán códigos cortos. Los nombres, porcentajes y detalles aparecerán al seleccionar para evitar superposiciones. Habrá una lista HTML de máquinas equivalente para acceso con teclado y para equipos sin soporte WebGL.

### Ficha de la máquina

Mostrar código, alias visual si existe, productos asociados, capacidad regular, capacidad extraordinaria, uso regular, uso extraordinario, utilización y holgura del período. Los límites provendrán de la corrida seleccionada, incluidas las simulaciones con factores de capacidad.

La ficha mostrará las unidades guardadas con la corrida. Si no están registradas, se indicará; no se completarán con la configuración actual. Un equipo con uso cero tendrá el estado «Sin carga en este período»; eso no implica una avería.

## 6. Tecnología seleccionada

| Herramienta | Función |
|---|---|
| `three` | Renderizado 3D del navegador. |
| `@react-three/fiber` | Integración de la escena con React. |
| `@react-three/drei` | Cámara, controles, etiquetas y geometrías auxiliares. |
| TypeScript y componentes React actuales | Paneles, controles, estado y adaptación de datos. |

OptiFactory usa React 19. Al instalar, seleccionar versiones compatibles de Fiber y Drei revisando sus dependencias pares; fijar las versiones resueltas en `package-lock.json` y verificar `npm ls` y la compilación.

La primera versión utilizará geometría creada en código. Esto permite controlar forma y color sin introducir un proceso obligatorio de Blender o una colección grande de archivos externos. Kenney Factory Kit queda como recurso opcional para mobiliario o accesorios que encajen con la dirección visual, revisando formato y licencia antes de incorporarlos.

Las skills no son una dependencia del simulador. `imagegen` puede ayudar a crear una referencia conceptual si se solicita una imagen adicional; el desarrollo del módulo se realizará en el repositorio React. La propuesta no requiere Unity ni cambios del solver.

## 7. Arquitectura y archivos

```text
apps/web/app/components/
  FactoryVisualizationModule.tsx       # Pantalla, controles y selección de corrida
  factory-3d/
    FactoryCanvas.tsx                  # Canvas, estados de carga y fallback
    FactoryScene.tsx                   # Composición del diorama
    FactoryEnvironment.tsx             # Piso, paredes, luces y accesorios
    MachineModel.tsx                   # Arquetipos y piezas comunes
    MachineIndicator.tsx               # Etiqueta, aro y utilización
    FactoryCamera.tsx                  # Límites, encuadre y restauración
    MachineDetails.tsx                 # Panel HTML y lista accesible
    PeriodPlayback.tsx                 # Reproducción de períodos
apps/web/app/lib/
  factory-scene-data.ts                # Adaptación y validación de datos
  factory-visual-manifest.ts           # Posiciones, colores y arquetipos ilustrativos
  factory-3d-types.ts                  # Tipos de la escena
apps/web/app/globals.css               # Layout y controles del módulo
apps/web/package.json                  # Dependencias 3D
apps/web/package-lock.json
```

Cargar el módulo WebGL de manera diferida y solo en cliente para integrarlo con Next.js. Los controles HTML y los mensajes de error podrán aparecer mientras carga la escena. Un fallo del canvas no deberá impedir usar el resto de la aplicación.

Separar la transformación de datos del código de renderizado: el adaptador produce una lista de máquinas con identificador estable, relaciones, posición visual y valores del período. La selección de máquina y producto se mantiene en React; las rotaciones decorativas se actualizan dentro del ciclo de animación sin cambiar el estado React en cada fotograma.

## 8. Datos y trazabilidad

Reutilizar las consultas autenticadas existentes:

- `GET /api/v1/production-resources/overview` para catálogo y relaciones.
- `GET /api/v1/production-optimization/overview` para las ejecuciones disponibles.
- `GET /api/v1/production-optimization/runs/{run_id}` para el plan y la instantánea.

Al visualizar una corrida, priorizar sus coeficientes y resultados guardados para identificar máquinas, períodos, relaciones de procesamiento y unidades. El catálogo activo puede aportar información complementaria solo si pertenece al mismo dataset. Si el catálogo o las relaciones no pueden verificarse, mostrar el límite y omitir el resaltado correspondiente.

Reglas que deben comprobarse:

- Cero mezcla de datos entre corridas o datasets.
- Interrumpir o descartar respuestas antiguas al cambiar rápidamente de ejecución.
- Al cambiar de corrida, ajustar producto y período si ya no existen y detener la reproducción.
- Diferenciar «sin datos», «sin corrida» y «uso igual a cero».
- Mantener el mismo identificador de máquina entre escena y panel de detalle.
- Tomar capacidades del plan guardado; la regla constante se aplica en el optimizador, no se recalcula con el catálogo desde la escena.
- No alterar USD, coeficientes, capacidades o resultados para producir una animación.

Para `Data_Short.xlsx` el resultado inicial tendrá 14 máquinas. Si aparece otro dataset con códigos desconocidos, el manifiesto asignará posiciones mediante un orden estable y usará equipos genéricos; si se necesita otro encuadre se recalculará el tamaño de la plataforma.

## 9. Animación de la escena

Usar movimiento discreto y legible: giro suave de algunos carretes de máquinas con carga, transición de indicadores y enfoque de cámara. El modo de reproducción avanza por meses y actualiza las cifras como valores discretos; una transición visual no debe sugerir resultados calculados para una fecha intermedia.

La velocidad decorativa será una decisión visual común, sin equivalencia con el tiempo de fabricación. No se mostrarán lotes viajando entre máquinas como si fueran eventos resueltos. Las pausas, el cambio de pestaña y la preferencia de movimiento reducido deberán detener o simplificar las animaciones.

## 10. Fases de ejecución y criterios de aceptación

| Fase | Trabajo | Resultado comprobable |
|---|---|---|
| 1 · Base visual | Instalar dependencias, canvas, cámara, plataforma, luces y tres máquinas representativas. | Vista navegable con formas suaves, paleta coherente y códigos legibles. Captura de cámara general y cercana. |
| 2 · Diorama completo | Biblioteca de piezas, distribución de las 14 máquinas, bobinas y accesorios. | Se entiende una fábrica de cables; los equipos se distinguen desde la vista general y ninguno queda oculto por las paredes. |
| 3 · Conexión de datos | Adaptador de corrida, indicadores de uso, selección de producto y detalle de máquina. | Los valores de una máquina y período coinciden con el resultado guardado y con el módulo 06. |
| 4 · Interacción y reproducción | Hover, selección, cámara de enfoque, recorrido de períodos, pausa y vista general. | Se recorren los 12 meses sin mover máquinas ni mezclar cifras; el modo pausado permanece quieto. |
| 5 · Rendimiento y acceso | Carga diferida, calidad adaptable, fallback, teclado y movimiento reducido. | La escena funciona en escritorio y móvil de prueba; el resto del sistema sigue usable sin WebGL. |
| 6 · Validación y entrega | Pruebas, revisión visual, documentación y capturas finales. | Build correcto, ausencia de errores de consola y recorrido completo con datos de prueba. |

La fase 1 establece la apariencia que se repetirá en la planta completa. La siguiente fase ajusta esa base si las capturas no reflejan la referencia, antes de multiplicar los equipos y accesorios. Esto es una comprobación visual del trabajo, sin requerir permisos nuevos para avanzar dentro del alcance aprobado.

## 11. Rendimiento: objetivos iniciales medibles

Tomar estas cifras como presupuesto de partida y medirlas en el equipo de presentación:

- Objetivo de 60 FPS durante navegación en escritorio; al menos 30 FPS en el móvil de prueba, registrando dispositivo, resolución y modo de calidad.
- Escena inicial de hasta unas 100.000 caras triangulares y 200 llamadas de dibujo; revisar si se excede y medir antes de aceptar aumentos.
- Reutilizar geometrías y materiales; agrupar o instanciar accesorios repetidos cuando aporte una mejora.
- Una sola luz principal con sombras y resolución moderada. Calidad baja con sombras reducidas o desactivadas.
- Limitar densidad de píxeles; ofrecer calidad baja y alta.
- Renderizar bajo demanda cuando la escena está quieta y mantener un ciclo continuo solo durante interacción o animación.
- Cargar cualquier accesorio externo desde archivos locales optimizados, evitando depender de un servidor de modelos durante la exposición.

## 12. Verificación necesaria

### Funcional y de datos

- Máquina 316 y un período de `Data_Short.xlsx`: capacidad, uso, holgura y porcentaje coinciden con el plan guardado.
- Máquina sin carga, sin corrida, corrida antigua sin unidades y simulación con capacidad modificada.
- Resaltado de un producto conforme a sus relaciones disponibles, sin inventar una secuencia entre máquinas.
- Cambio rápido de corrida o período durante una consulta pendiente.
- Pausar, reanudar, cambiar de módulo y volver sin temporizadores o contextos WebGL abandonados.
- Renderizar todos los códigos exactamente una vez y mantener la distribución estable.

### Visual y de navegación

- Capturas de la escena general, una máquina seleccionada, un producto resaltado y vista móvil.
- Etiquetas legibles con el zoom inicial y sin cubrir todo el diorama.
- Foco visible, selección por teclado desde la lista HTML y recorrido con controles táctiles.
- Fallback cuando falla WebGL y preferencia de movimiento reducido.
- Navegación de vuelta al optimizador conservando el funcionamiento del resto de módulos.

### Pruebas técnicas

Ejecutar `npm run build`. Añadir pruebas del adaptador si se incorporan transformaciones de datos: identidad de máquinas, períodos válidos, capacidad cero y rechazo de mezcla entre datasets. La animación visual se verificará en navegador y no mediante pruebas que copien la geometría del código. Repetir las pruebas del backend solo si se modifica su contrato o lógica.

## 13. Definición de entrega terminada

La entrega debe incluir una escena WebGL completa y cuidada, con la dirección artística acordada, selección de máquinas y productos, controles de cámara, reproducción mensual, datos vinculados a una corrida y accesibilidad mediante una alternativa HTML. Se entregarán capturas y evidencia del rendimiento medido y de la compilación.

La documentación explicará que el sistema reproduce resultados agregados del modelo mediante una distribución ilustrativa. Las capacidades constantes, los costos y el plan productivo se mantienen bajo sus reglas actuales; la visualización no exige modificar el MILP.

## 14. Referencias técnicas

- [React Three Fiber: repositorio e integración con React](https://github.com/pmndrs/react-three-fiber).
- [Drei: componentes auxiliares de React Three Fiber](https://github.com/pmndrs/drei).
- [React Three Fiber: rendimiento, reutilización y renderizado bajo demanda](https://r3f.docs.pmnd.rs/advanced/scaling-performance).
- [Kenney Factory Kit: recurso opcional de objetos industriales, licencia CC0](https://kenney.nl/assets/factory-kit).

Los repositorios se usarán como dependencias o referencia técnica. No se necesita copiar otro proyecto completo para integrar la escena en OptiFactory.
