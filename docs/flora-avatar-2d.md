# Flora 2D animada

El avatar conserva `frontend/assets/flora/flora-referencia.png` como imagen base en Dashboard y Chatbot. La imagen RGB de 1086 x 1448 no se edita ni se reemplaza. `frontend/js/flora-avatar.js` dibuja las capas faciales en un lienzo transparente encima de esa referencia.

## Estados y animación

- `idle`: parpadeo con intervalos variables y microanimación de respiración visual.
- `listening`: ojos ligeramente entornados mientras el reconocimiento de voz está activo.
- `thinking`: mirada lateral mientras el chatbot espera la respuesta.
- `speaking`: alterna los fotogramas de boca abierta únicamente entre `SpeechSynthesis.onstart` y `onend`; pausa, cancelación y error detienen el movimiento.
- `success`: ojos cerrados y sonrisa breve.
- `error`: ojos de atención/preocupación.
- `attention` y `paused`: mantienen el estado correspondiente sin iniciar la animación de labios.

El parpadeo usa un temporizador persistente, independiente de los cambios de estado, por lo que recibir otro mensaje no reinicia ni desactiva la animación. `prefers-reduced-motion` desactiva los ciclos automáticos; la capa facial sigue sincronizada con el tamaño del avatar. Los controles de voz y la selección de voz española existentes no se reemplazan.

Las hojas de ojos y boca se miden y colocan sobre las facciones de la referencia. La boca utiliza una máscara difuminada para evitar mostrar los rectángulos opacos de piel que rodean los recortes del atlas. El movimiento de boca es aproximado por fotogramas durante la voz: `SpeechSynthesis` no proporciona fonemas ni amplitud para sincronización labial fonética.

## Hoja de expresiones y límites 2D

`flora-expresiones.png` es una hoja opaca de 5 x 2 con rótulos incrustados y un encuadre distinto. No se superpone sobre la referencia, para no reemplazar su cara ni mostrar el fondo cuadriculado. Sus paneles etiquetados se usan como mapa semántico de los estados; los cambios visibles se componen con los atlas de ojos y boca.

La referencia es una ilustración plana, no un puppet 2D con capas de cabeza, brazos o cuerpo. La respiración se representa mediante un desplazamiento/escala uniforme muy leve, no por deformación anatómica. No hay movimiento independiente de cabeza o brazos ni gesto real de bienvenida con la mano; para ello hacen falta capas separadas, alineadas y con pivotes. El gesto existente solo resalta brevemente el marco.

## Recursos observados

| Archivo | Formato y dimensiones | Uso |
| --- | --- | --- |
| `flora-referencia.png` | PNG RGB, 1086 x 1448 | Ilustración de cuerpo completo conservada como base. |
| `flora-ojos.png` | PNG RGBA, 1536 x 1024 | Atlas de ojos 4 x 3 usado para mirada y parpadeo. |
| `flora-boca.png` | PNG RGBA, 1448 x 1086 | Atlas de boca 4 x 2 usado para sonrisa y fotogramas de voz. |
| `flora-expresiones.png` | PNG RGB, 1774 x 887 | Hoja 5 x 2 usada como referencia para mapear estados; no se dibuja directamente. |

El avatar 2D activo no carga el GLB ni requiere servicios o dependencias adicionales. El modelo original y sus recursos se conservan.
