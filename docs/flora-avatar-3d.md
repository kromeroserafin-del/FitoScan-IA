# Avatar 3D de Flora

El modelo activo se creó en VRoid Studio y se exportó como `Flora_FitoScan.vrm`.
El navegador carga ese archivo VRM 1.0 en el panel y el chat. Los módulos JavaScript
aplican los movimientos y las expresiones durante la interacción.

El exportador anterior `blender/export_flora_glb.py` pertenece al flujo histórico
de exportación GLB y se archivó fuera del proyecto activo, con un respaldo ZIP
verificado. El frontend carga Flora sin recurrir a ese exportador, que tampoco es
necesario para iniciar la API o el lanzador.

## Integración

- `frontend/js/flora-avatar-3d.js` inicializa Three.js y carga directamente
  `frontend/assets/flora/Flora_FitoScan.vrm`.
- `frontend/chatbot.html` y `frontend/dashboard.html` fijan Three.js 0.169.0 y
  `@pixiv/three-vrm` 3.3.0 con import maps. `@pixiv/three-vrm-animation`
  3.3.0 se importa solo cuando se solicita una animación VRMA.
- Las responsabilidades se dividen en `flora-avatar-behavior.js`
  (estados/selección contextual), `flora-avatar-motion.js` (huesos y poses),
  `flora-avatar-expressions.js` (morphs y parpadeos), `flora-avatar-camera.js`
  (encuadre, seguimiento ocular/cursor), `flora-avatar-inactivity.js`
  (temporizador y pausa/resume), `flora-avatar-autonomy.js` (selección de
  actividades de ocio), `flora-avatar-voice.js` (visemas) y
  `flora-avatar-vrma.js` (carga opcional de clips).
- El servidor estático del frontend entrega el modelo y los módulos directamente.
- La imagen y el componente facial 2D se montan primero. El canvas WebGL los
  oculta solo después de cargar y encuadrar el VRM correctamente. Si falla el
  CDN, WebGL o el modelo, el respaldo 2D permanece visible.
- El render usa fondo transparente, cámara adaptada al contenedor, luces
  hemisférica/direccionales, DPR máximo 1.5, 30 FPS y pausa al ocultar la
  pestaña. El encuadre habitual es de cintura hacia arriba y se calcula con el
  tamaño y la relación de aspecto del contenedor. Escritura y micrófono cambian
  suavemente a primer plano; solo las actividades autónomas usan cuerpo
  completo. La escena respeta `prefers-reduced-motion`.
- Antes de encuadrar, el módulo desplaza el nodo raíz usando el mínimo Y del
  bounding box para apoyar el modelo en `y=0`. Un plano transparente recibe
  sombras suaves y una sombra de contacto discreta refuerza el apoyo visual.
  Los huesos de cadera, muslos, rodillas y pies se mezclan suavemente durante
  lectura/escucha. Las cadenas de muslo-rodilla-pie usan IK analítico de dos
  segmentos: los objetivos de tobillo quedan bloqueados en el espacio del
  mundo durante las poses y se desplazan solo en pasos procedurales. La
  orientación de ambos pies se conserva para evitar deslizamiento y mantener
  las   plantas niveladas.

## Inspección del modelo

Se leyó el encabezado GLB y el JSON VRM: contenedor glTF 2.0, extensión
`VRMC_vrm` con `specVersion` 1.0, 167 nodos, 3 mallas y 54 huesos humanoides.
El modelo incluye cabeza, cuello, columna/pecho, ambos brazos y manos, además
de huesos de dedos. El rostro tiene 57 morph targets; las expresiones VRM
inspeccionadas enlazan morphs faciales para `happy`, `surprised`, `sad`,
`relaxed`, `neutral`, `blink`, `blinkLeft`, `blinkRight` y cinco visemas
(`aa`, `ih`, `ou`, `ee`, `oh`).

La pose de los brazos del archivo es horizontal. El módulo establece una pose
de reposo inclinada y mezcla con interpolación los offsets de cabeza, cuello,
columna, pecho, hombros, brazos y muñecas respecto a los quaternions originales.
Se limita cada offset para no forzar las articulaciones. Los gestos de escucha,
pensamiento, cabello/cabeza, cadera y manos juntas emplean IK de brazo a
objetivos cercanos; los huesos de dedos se consultan de manera opcional y solo
se animan cuando están presentes.

En espera se elige un gesto con ponderación cada 5–15 segundos, sin repetir el
anterior. Incluye cambios de peso, pasos cortos, estiramiento, rascarse o
acomodarse el cabello, manos juntas, gestos de humor y baile de baja
probabilidad. La prioridad de interacción cancela estas acciones al entrar en
lectura, escucha, pensamiento o habla. Se respeta `prefers-reduced-motion`.
Escucha, pensamiento y habla usan ciclos propios y variados. El clasificador
local de texto reconoce saludos, despedidas,
recomendaciones, advertencias, noticias positivas, mensajes graves, preguntas
y listas para escoger expresión y gesto; no llama a otro servicio de IA.
Al escribir, Flora flexiona las piernas, baja la pelvis, inclina torso y cabeza
hacia delante y la cámara realiza un acercamiento al rostro usando la cabeza
actual como foco. Al escuchar, se acerca aún más, lleva inicialmente la mano a
la oreja, asiente y, tras tres segundos, adopta una flexión profunda asimétrica.
El encuadre sigue la cabeza animada para que ojos y rostro permanezcan a la
vista. La mirada se ancla a la altura de la cabeza, escanea suavemente el área
de escritura, sigue el cursor con amplitud limitada y vuelve al centro cuando
este sale de la ventana. Al terminar la escucha sin respuesta, `standing_up`
suaviza el regreso a la postura de reposo.

## Espera autónoma

`flora-avatar-inactivity.js` utiliza un timeout productivo de exactamente
`60000` ms. Cada evento de escritura, teclado, puntero o foco reinicia el
contador. Reconocimiento/escucha, procesamiento (`thinking`), voz (`speaking`),
pausa, saludo, error y transiciones breves suspenden el contador conservando
el tiempo restante; la pestaña oculta también lo pausa. Al comenzar una nueva
consulta, el contador vuelve a sesenta segundos y no descuenta el tiempo de
procesamiento ni de reproducción TTS.

Al alcanzar el umbral sin movimiento reducido, `flora-avatar-autonomy.js`
inicia una carrera procedural hacia el fondo de la escena y escoge actividades
ponderadas sin repetir inmediatamente: giros de dos o tres vueltas, pasos
laterales, baile con pasos alternos, exploración, gestos graciosos, saltos y
posturas bajas de sentarse/arrodillarse seguidas de levantarse. El controlador
de movimiento anima la raíz con límites de escena y coordina las piernas y los
pies con IK y bloqueo durante el apoyo; la cámara cambia al encuadre de cuerpo
completo y sigue la raíz.

Un evento de teclado, escritura, foco o puntero interrumpe el ocio de inmediato:
la raíz vuelve suavemente al punto inicial, Flora se levanta mediante la
transición de pelvis y la cámara recupera el encuadre normal o el primer plano
de escritura/escucha. Con `prefers-reduced-motion: reduce` no se inicia el modo
recreativo.

## Estados y voz

`frontend/js/avatar.js` conserva la API de estados ya usada por `chatbot.js`
y la amplía con `reading_input`, `listening_close`, `listening_kneel`,
`speaking_explain`, `waiting` y `greeting`. El foco/escritura del input activa
los estados internos `typing_closeup` y `reading_down`, con movimiento de
piernas, pelvis y torso, mirada descendente y acercamiento físico de cámara;
una pausa de 950 ms cambia a `waiting`. Al activar el micrófono comienza
`listening_closeup` con `hand_to_ear` y asentimientos, y si sigue activo durante
3 segundos pasa a `kneeling`. El fin de escucha pasa brevemente por
`standing_up`. `speaking_explain` se normaliza a `speaking`; `idle` se
normaliza a `idle_dynamic`, con acciones como `weight_shift`, `step_left`,
`step_right`, `stretch`, `scratch_head`, `funny_gesture` y `casual_dance`.
`frontend/js/flora-avatar.js` traduce los estados a los estados visuales 2D
existentes, incluidos `standing_up`, para conservar el fallback.

El estado hablado incluye el texto de la respuesta y el índice de palabra que
entrega `SpeechSynthesis.onboundary`. El saludo se inicia al abrir el chatbot;
la voz, el micrófono, la pausa y los controles TTS existentes no se reemplazan.

Durante `speaking`, los límites de palabra seleccionan una vocal cercana en el
texto y se suaviza el morph correspondiente entre `aa`, `ih`, `ou`, `ee` y
`oh`. Si el navegador no entrega límites, se usa una secuencia heurística de
vocales del texto. `SpeechSynthesis` no entrega fonemas ni amplitud, por lo
que no es sincronización fonética exacta. Durante las explicaciones se conserva
el encuadre de cintura hacia arriba; el cuerpo completo se reserva para las
actividades autónomas.

No hay archivos `.vrma` en `frontend/assets/flora/`. Se verificó el API
compatible de three-vrm-animation 3.3.0 y se expone
`window.floraAvatar3d.playVRMA(ruta)` / `stopVRMA()` para clips VRMA compatibles
cuando se añadan; el import dinámico evita cargar ese paquete en el flujo
normal. No se reporta una prueba de reproducción VRMA porque no existe un clip.

## Validación

Se verificó en navegador la carga del VRM (modo `3d`, versión de integración
`1.2`), el encuadre habitual de medio cuerpo y el umbral productivo de
`60000` ms. Un test de reloj simulado comprobó el reinicio del contador a
`60000` ms, la pausa durante `thinking` y `speaking_explain`, y el disparo solo
tras reanudar en `idle`. También se verificó la
interrupción del modo autónomo al escribir en el input y el retorno a
`reading_input`, con la cámara dejando el perfil de cuerpo completo.

Se avanzaron individualmente las acciones procedurales sobre el VRM cargado:
carrera (desplazamiento de raíz de 0.36 m tras 2 s), dos vueltas seleccionadas
(12.12 rad tras 7.5 de los 8 s del ciclo medido), paso lateral (0.09 m durante
la fase probada), baile
(desplazamiento visible de un pie de 0.06 m), gesto gracioso, exploración,
sentarse, arrodillarse, saltos y levantarse. El mínimo del bounding box se
mantuvo en `y=0` durante carrera, postura sentada y arrodillada; durante el
salto medido fue `y=0.034`, por encima del plano. El `hipDrop` medido fue
`0.48` m al sentarse y `0.46` m al arrodillarse, y volvió prácticamente a cero
al levantarse.

La proyección de cámara mantuvo cabeza y caderas dentro del encuadre normal
(NDC Y `0.129` y `-0.678`); en primer plano la cabeza quedó en NDC Y `-0.108`.
En cuerpo completo, cabeza y pie quedaron dentro del área visible (NDC Y
`0.566` y `-0.716`). Se verificó el encuadre habitual y el acercamiento al
rostro al escribir (0.77 m de cámara a foco tras 0.5 s de interpolación). En
escucha, la mano quedó a 0.154 m de la cabeza y el foco a 0.86 m; el cambio a
`kneeling` ocurrió a los 3 segundos en la prueba previa. En la flexión profunda
asimétrica, la rodilla posterior quedó a
unos 0.05 m del suelo y la otra a 0.28 m, sin penetrar el plano; tras la
transición ambos tobillos volvieron a `y=0.109` y la pelvis recuperó su altura.
El límite inferior del modelo permaneció en `y=0` durante la flexión.
El panel respondió a dos relaciones de aspecto: en una ventana de `1280x800`
el avatar midió `203x243` px y la distancia normal fue `1.94` m; en `390x844`
midió `91x127` px y la distancia fue `2.27` m. Las manos de explicación
quedaron dentro del encuadre móvil (NDC X `±0.891`).
También se comprobaron desplazamiento y elevación de un paso, cambio de peso,
manos juntas, mano a cabeza, lectura descendente, pensamiento, visema de habla,
retorno `standing_up`, y compatibilidad del estado de retorno con el avatar 2D.
La ejecución del chatbot generó errores de conexión a la API porque el backend
no estaba encendido; no se atribuyen al avatar. Las pruebas del backend se ejecutan con
`backend/.venv/Scripts/python.exe -m pytest backend/tests -q`.
