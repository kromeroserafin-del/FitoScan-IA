# Recursos de Flora 2D, VRM y GLB legado

## Avatar 3D VRM

`Flora_FitoScan.vrm`, creado en VRoid Studio, es el modelo activo de Flora en Dashboard y Chatbot. Se
carga directamente como VRM 1.0 desde `frontend/js/flora-avatar-3d.js`; la
escena usa Three.js 0.169.0 y `@pixiv/three-vrm` 3.3.0, fijados en los mapas de
importación de ambas páginas. El servidor estático Python existente sigue
sirviendo la web y el archivo de modelo, sin cambios al lanzador.

La inspección del contenedor VRM verificó 54 huesos humanoides (incluidos cabeza, cuello,
pecho, brazos, manos y dedos) y los presets faciales `happy`, `surprised`,
`sad`, `relaxed`, `neutral`, `blink`, `blinkLeft`, `blinkRight` y las vocales
`aa`, `ih`, `ou`, `ee`, `oh`. Los cinco visemas y las expresiones de estado
tienen morph targets ligados al rostro. La postura base de los brazos es
horizontal; el módulo aplica una pose de reposo inclinada hacia abajo y una
animación breve del brazo y la muñeca para el saludo. La lógica está separada
en módulos de comportamiento, movimiento humanoide, expresiones, cámara,
visemas y carga VRMA opcional.

Las animaciones 3D reutilizan los estados `idle`, `attention`, `listening`,
`thinking`, `speaking`, `success`, `error` y `paused` del avatar/chatbot. La
voz continúa usando `SpeechSynthesis` y la selección de voz actual. Como esa
API no expone fonemas ni amplitud, los eventos de palabra orientan una
aproximación mediante vocales del texto, no una transcripción fonética exacta.
En espera se elige un gesto distinto cada 5–15 segundos; los gestos cambian
según palabras clave locales de la respuesta. La respiración, mirada, pose y
parpadeo se actualizan con render limitado a 30 FPS; este se suspende mientras
la pestaña está oculta y el DPR se limita a 1.5. El cursor controla la mirada
de manera moderada.

No hay clips `.vrma` en la carpeta de recursos. La carga opcional usa
`@pixiv/three-vrm-animation` 3.3.0 si se llama a
`window.floraAvatar3d.playVRMA(ruta)`; `stopVRMA()` devuelve el control al
animador procedural.

El avatar 2D original se inicializa primero y queda visible hasta que carga el
VRM. Si falta WebGL, Three.js, la conexión a jsDelivr o falla el modelo, se
mantiene la ilustración 2D y se registra el error. El archivo VRM y los PNG
originales no se alteran. Three.js y three-vrm se descargan del CDN fijado,
por lo que el modo 3D requiere conexión a Internet; el respaldo 2D no.

## Recursos 2D inspeccionados

| Archivo | Formato y dimensiones | Uso/limitación |
| --- | --- | --- |
| `flora-referencia.png` | PNG RGB, 1086 x 1448 | Referencia opaca de cuerpo completo; se conserva sin editar. |
| `flora-ojos.png` | PNG RGBA, 1536 x 1024 | Hoja 4 x 3 de recortes de ojos con transparencia; sus fotogramas se registran sobre la referencia en el componente 2D. |
| `flora-boca.png` | PNG RGBA, 1448 x 1086 | Hoja 4 x 2 de recortes del rostro inferior; se usa una máscara suave para evitar los parches opacos de piel alrededor de la boca. |
| `flora-expresiones.png` | PNG RGB, 1774 x 887 | Hoja 5 x 2 con fondo cuadriculado y rótulos incrustados; sirve como mapa semántico de estados y no se superpone sobre la cara original. |

Los PNG originales se conservan intactos. `frontend/js/flora-avatar.js` carga los atlas de ojos y boca y compone sus recortes en un lienzo transparente sobre `flora-referencia.png`. La hoja de expresiones no se dibuja directamente porque su fondo y sus rótulos están incrustados y su encuadre no coincide con la referencia.

El frontend usa `flora-referencia.png` en Dashboard y Chatbot. La implementación actual de los estados y límites faciales está documentada en `docs/flora-avatar-2d.md`.

## Auditoría del GLB original

`flora-avatar.glb` conserva el armature de 15 huesos y 7 clips originales.
Sus 64 piezas de Flora están parentadas directamente a los huesos (por ejemplo,
rostro→`head`, boca→`jaw`, brazo→`upper_armL`); el nodo restante es el suelo de
estudio. Three.js puede animar esa jerarquía aunque el archivo no tenga mallas
`SkinnedMesh`, atributos de pesos (`JOINTS`/`WEIGHTS`) ni morph targets. El
modelo original y `flora-referencia.png` no se modifican.

Los clips originales incluyen `Flora_Interaccion_Demo` y seis clips de ojos.
Estos últimos escalan verticalmente iris, blanco ocular y pupila: son piezas
articuladas independientes, no párpados ni morphs faciales. El GLB se conserva
como recurso histórico. El avatar 3D activo usa el VRM.

## Integración 2D activa

`frontend/js/flora-avatar.js` usa la imagen de referencia y los atlas faciales;
`frontend/js/avatar.js` conecta los estados del Chatbot con el avatar en ambas
páginas. El parpadeo conserva un temporizador propio y la boca se anima mientras
la voz española del navegador está reproduciendo una respuesta.

## Límites verificados

- El GLB tiene piezas rígidas parentadas a huesos; no hay deformación continua
  ni morph targets. Algunas articulaciones pueden mostrar uniones.
- El movimiento labial es aproximado por fotogramas; `SpeechSynthesis` no expone
  visemas ni amplitud para sincronización fonética.
- La ilustración sigue siendo plana: no permite movimiento independiente de
  cabeza, brazos ni gesto de bienvenida con la mano.

`prepare_flora_workspace.py` es una herramienta histórica de preparación y
exportación del GLB. El código web carga directamente el VRM; el exportador
anterior de la carpeta `blender/` se conserva en el archivo externo del proyecto.
