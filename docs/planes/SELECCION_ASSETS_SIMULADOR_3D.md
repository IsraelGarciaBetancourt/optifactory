# Selección visual para el simulador 3D

**Módulo:** 09 — Simulador 3D de fábrica  
**Estado:** selección para diseño; una parte de los modelos está integrada en la primera versión del módulo.  
**Paquete revisado:** Kenney Factory Kit 3.0, proporcionado para el proyecto.

La escena será una maqueta sencilla de una fábrica de cables. La prioridad es reconocer las máquinas y entender visualmente cómo avanza un producto. No hace falta asignar una máquina industrial específica a cada etapa: se pueden repetir modelos y diferenciarlos con color, código y pequeños detalles.

## Máquinas elegidas

Las imágenes son las vistas previas incluidas en el paquete. Cada nombre corresponde a un archivo `.glb` dentro de `Models/GLB format/`.

| Vista | Modelo | Uso propuesto |
|---|---|---|
| ![Máquina básica](assets/kenney-factory-kit/machine.png) | `machine.glb` | Equipo genérico principal. Se puede repetir con distintos colores y códigos. |
| ![Máquina con ventana](assets/kenney-factory-kit/machine-window.png) | `machine-window.glb` | Variante con ventana para dar variedad sin cambiar el lenguaje visual. |
| ![Máquina con ventana dividida](assets/kenney-factory-kit/machine-window-bar.png) | `machine-window-bar.glb` | Otra variante de equipo cerrado; útil cuando varias máquinas estén próximas. |
| ![Máquina reforzada](assets/kenney-factory-kit/machine-fortified.png) | `machine-fortified.glb` | Equipo con silueta más robusta para intercalar entre las variantes anteriores. |
| ![Máquina con abertura](assets/kenney-factory-kit/machine-connection-hole.png) | `machine-connection-hole.glb` | Variante con abertura superior, para romper la repetición. |
| ![Máquina con conexión](assets/kenney-factory-kit/machine-connection-pipe.png) | `machine-connection-pipe.glb` | Variante con conexión superior; opcional para algunos equipos. |
| ![Cama de máquina](assets/kenney-factory-kit/machine-bed.png) | `machine-bed.glb` | Pieza complementaria para formar una estación visualmente distinta. |

La relación entre cada código de máquina y su modelo será una decisión visual estable. Las formas no afirman el tipo real ni la función técnica de cada máquina.

## Recorrido y ambiente

| Vista | Modelo | Uso propuesto |
|---|---|---|
| ![Transportador corto](assets/kenney-factory-kit/conveyor.png) | `conveyor.glb` | Conectar visualmente estaciones cercanas. |
| ![Transportador largo](assets/kenney-factory-kit/conveyor-long.png) | `conveyor-long.glb` | Tramos más largos entre estaciones. |
| ![Transportador de rodillos](assets/kenney-factory-kit/conveyor-bars.png) | `conveyor-bars.glb` | Dar variedad a algunos tramos del recorrido. |
| ![Curva de transportador](assets/kenney-factory-kit/conveyor-corner.png) | `conveyor-corner.glb` | Cambiar la dirección del recorrido cuando la composición lo necesite. |
| ![Arco](assets/kenney-factory-kit/scanner-low.png) | `scanner-low.glb` | Marcar una estación o un punto de paso con una silueta reconocible. |
| ![Panel de control](assets/kenney-factory-kit/screen-panel-small.png) | `screen-panel-small.glb` | Detalle puntual junto a una estación o entrada de la planta. |
| ![Caja](assets/kenney-factory-kit/box-large.png) | `box-large.glb` | Unas pocas cajas para identificar entrada o salida de material. |
| ![Flecha](assets/kenney-factory-kit/arrow-basic.png) | `arrow-basic.glb` | Señalar el sentido visual del flujo cuando ayude a leerlo. |
| ![Piso](assets/kenney-factory-kit/floor-large.png) | `floor-large.glb` | Base modular opcional; comparar con un piso simple hecho en la escena. |

Los transportadores y flechas son recursos ilustrativos: el dataset actual no establece la ubicación física ni el orden de paso entre máquinas concretas. Se pueden mostrar las etapas conocidas en orden y las máquinas asociadas al producto; cualquier conexión máquina a máquina propuesta visualmente debe identificarse como ilustrativa, sin presentarla como ruta observada o calculada.

## Composición y colores

- Vista inicial en tres cuartos, con suficiente espacio entre máquinas y un recorrido fácil de seguir. El producto seleccionado puede destacarse con un indicador que avance por el recorrido ilustrativo.
- Repetir unos pocos modelos de máquina y variar su color de identidad. Propuesta inicial: turquesa `#66C8BF`, coral `#EE9677`, lavanda `#A999D6` y mostaza `#E7BF69`, sobre piso gris cálido `#DCDDD7`.
- El código de cada máquina debe ser legible y permanecer asociado al mismo equipo. La selección y el porcentaje de uso deben tener indicadores propios para que no dependan solo del color.
- Usar pantallas, cajas y arcos con moderación. Añadir bobinas de cable sencillas como geometría propia si se necesitan para identificar el contexto; esta selección no identifica una bobina en el paquete.
- Animar el avance como presentación visual, sin atribuir al movimiento velocidades ni tiempos de operación que los datos no registran.

Los GLB seleccionados comparten la textura externa `Textures/colormap.png`. Para distinguir colores, conservar esa textura al incorporar los modelos y preparar variantes de material o de la paleta; un tinte uniforme puede alterar también detalles y acentos. Evitar modificar un material compartido si el cambio debe afectar solo a una máquina. Revisar el resultado visual antes de fijar los colores definitivos.

## Origen y uso

- Origen local revisado: `/Users/israelgarcia/Downloads/Investigacion Operativa/OptifactoryAssets/kenney_factory-kit_3.0/`.
- Modelos originales: `Models/GLB format/`; vistas previas originales: `Previews/`. Las imágenes de este documento son copias de esas vistas previas para facilitar la revisión.
- El archivo `License.txt` del paquete identifica Factory Kit 3.0 como obra de Kenney bajo **CC0** y permite su uso personal, educativo y comercial. El crédito a Kenney es voluntario.
- La primera versión usa varias máquinas, un transportador, un panel y una caja. Los GLB incorporados conservan la textura compartida y la licencia en `apps/web/public/models/factory-kit/`.
