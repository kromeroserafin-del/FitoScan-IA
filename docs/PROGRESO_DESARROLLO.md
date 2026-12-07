# Progreso de FitoScan IA

## Recuperación de «Ver zonas afectadas» · 7 de diciembre de 2026

El historial Git y el respaldo anterior a ONNX muestran dos bloqueos. `backend/app/services/diagnosis_service.py` omitía U-Net si faltaba identificar la especie o el diagnóstico era no concluyente. Después, solo adjuntaba al resultado las mediciones de U-Net. `frontend/js/diagnostico.js` daba prioridad a obtener la máscara binaria antes de abrir el PNG del realce, y los registros aproximados quedaban sin acceso al realce en el visor.

El piloto de manzano conserva su validación. `backend/app/services/segmentation_service.py` usa ONNX si existe la exportación declarada o Keras si solo está disponible el original. Se verificó por separado que ambos motores procesan la misma foto de manzano con roya del cedro y estiman **2,60 %** sobre el tejido. Se mantiene el umbral de lesión del piloto. Sin evidencia para habilitar U-Net fuera de ese dominio, se recuperaron los rangos HSV del método anterior, en `backend/app/services/image_processing.py`. El nuevo realce se limita a manchas amarillas o marrones cerca de tejido verde y se etiqueta como orientativo. Este método guarda una superposición real, sin porcentaje de lesión, gravedad ni máscara U-Net.

El visor pide primero la foto y la superposición guardada. «Ver zonas afectadas» y «Ampliar» funcionan con el PNG de superposición. La máscara binaria queda como opción independiente. Cuando hay foto y máscara real, también se puede ajustar la opacidad sobre el original. El resultado, la vista activa y los archivos recuperados conservan la persistencia de sesión existente.

## Identidad visual y visor U-Net · 7 de diciembre de 2026

- **Identidad.** Los seis módulos autenticados comparten la cabecera y la navegación generadas por `frontend/js/nav.js`. `frontend/css/identidad.css` y `frontend/assets/fitoscan-icons.svg` dan a todas las páginas el mismo nombre FitoScan IA, marca e iconos SVG locales. El menú móvil mueve el foco al abrirse y lo devuelve al cerrarse con Escape. Inicio de sesión, registro y recuperación usan la misma marca.
- **Diagnóstico.** `frontend/diagnostico.html`, `frontend/css/diagnostico.css` y `frontend/js/diagnostico.js` destacan la acción de analizar y distinguen cambiar, eliminar y reiniciar. El visor mantiene una sola imagen y ofrece las tres vistas con zoom. Solo habilita una vista al comprobar que el navegador puede decodificar su archivo. La superposición usa la foto original y los píxeles de la máscara real cuando ambos están disponibles. Si falta la foto o la máscara, puede abrir el PNG de superposición ya generado por el servidor. Las tarjetas de recomendaciones agrupan el texto existente y limitan un diagnóstico no concluyente a acciones de observación, nueva captura o consulta profesional.
- **Dónde se bloquea U-Net.** La consulta pública de Render sirvió `diagnostico.js?v=24` y devolvió HTTP 401 para el estado del modelo sin autenticación. La rama remota registrada contiene los pesos Keras del piloto. Cargar los pesos confirma disponibilidad del motor. El servicio aún exige un manzano identificado y un diagnóstico admitido antes de ejecutar la inferencia. El servicio local distingue planta sin identificar de enfermedad no concluyente y reconoce la autoridad botánica en `Malus domestica Borkh.`. Un nombre científico de otra especie excluye la foto aunque el nombre común sugiera manzano.
- **Archivos y cálculo.** El modelo usa RGB de 128 × 128, reescala dentro de la red y aplica el umbral 0,55 a la lesión. El porcentaje se calcula sobre el tejido predicho, sin contar el fondo. Una máscara generada con cero píxeles blancos sigue siendo válida. Un diagnóstico fuera de dominio carece de máscara y porcentaje. Si falta un PNG de un registro anterior, el visor informa la pérdida del archivo. El disco de Render Free sigue siendo efímero. [Render Free](https://render.com/docs/free#local-files-lost-on-redeploy).

### Verificación

Edge abrió las nueve páginas con el nombre FitoScan IA. Se comprobaron los seis enlaces de navegación con iconos, el estado activo, el foco y Escape en el menú móvil y la ausencia de desbordamiento de los controles a 390, 820, 1024 y 1440 píxeles. La fotografía seleccionada se mantuvo al navegar a Flora y volver. FastAPI ejecutó U-Net en ONNX sobre una foto reservada con roya del cedro, produjo una máscara con valores 0 y 255 y calculó **2,60 %** de tejido afectado. Se verificaron la superposición, el cambio de opacidad, el zoom de las tres vistas y la entrega del porcentaje a Flora. Seguimiento reutilizó la foto guardada. Una hoja de manzano sano produjo una máscara íntegramente negra y **0,00 %**. La foto de control de soja con diagnóstico no concluyente conservó la vista original sin máscara, porcentaje ni tratamiento químico.

Las tres fotografías eran reales. Se usaron etiquetas de referencia para la identificación en el flujo de Gemini y una respuesta controlada para Flora. Pasaron las seis pruebas del servicio de segmentación. El proceso local de FastAPI alcanzó un pico de **222,7 MiB** durante el recorrido, que incluyó el clasificador de intenciones y seguimiento. El piloto local sigue usando ONNX de carga diferida. Falta medir la latencia y el pico de memoria en la instancia Linux de Render con PostgreSQL y tráfico real. Los cambios quedan locales para revisión en Windows.

### Auditoría de remolacha y centeno

En el archivo local de PSNC, la comparación por tamaño y CRC encontró 40 originales de remolacha presentes en las carpetas de tejido y lesión. Se confirmó la igualdad binaria foto a foto. Centeno tuvo cero coincidencias. Al comprobar la geometría y descartar pares con más del 2 % de lesión anotada fuera del tejido anotado, quedaron 14 pares utilizables de remolacha, todos con lesión. Las máscaras monocromas de bordes suavizados se binarizaron con umbral 128. Se reservaron tres fotos para validación y tres para prueba, agrupadas por fecha EXIF y similitud perceptual. El entrenamiento experimental incorporó ocho fotos a las particiones existentes y preservó la U-Net original. [Dataset PSNC, CC BY 4.0](https://zenodo.org/records/14707857).

Se entrenaron **10 épocas en CPU local** con 206/48/51 imágenes de entrenamiento, validación y prueba. Se partió del Keras del piloto. Keras seleccionó la época 9 por IoU de validación. En la evaluación posterior, el umbral 0,55 se eligió con la partición de validación.

| Prueba reservada | IoU lesión | Dice lesión | Precisión | Recall | IoU tejido |
|---|---:|---:|---:|---:|---:|
| Piloto sobre remolacha, 3 fotos | 0,0000 | 0,0000 | 0,0000 | 0,0000 | 0,1769 |
| Candidato sobre remolacha, 3 fotos | 0,0270 | 0,0526 | 0,0806 | 0,0391 | 0,3025 |
| Candidato sobre las 51 fotos | 0,4940 | 0,6613 | 0,6133 | 0,7174 | — |

El candidato queda archivado en `backend/runs/unet-remolacha-experimental` con pesos, metadatos y métricas. La remolacha carece de un conjunto sano independiente y el rendimiento medido está por debajo del criterio del piloto. El artefacto activo sigue siendo el ONNX de manzano. La vía gratuita para ampliar el dominio es añadir anotaciones alineadas de tejido y lesión, incluir hojas sanas y fotos sin plantas, dividir por sesiones de captura y seguir entrenando en CPU local con el flujo existente.

## Sesión de trabajo entre módulos · 7 de diciembre de 2026

- **Sesión y archivos.** `frontend/js/sesion-trabajo.js` separa los estados por pestaña y por credencial autenticada. `sessionStorage` conserva identificadores, preferencias y borradores de texto. IndexedDB conserva fotografías seleccionadas y los archivos del visor de diagnóstico con caducidad de siete días. Cerrar sesión limpia el estado y los archivos temporales asociados. El navegador puede restaurar una pestaña con su sesión previa. Una pestaña nueva comienza sin actividades temporales.
- **Diagnóstico.** `frontend/js/diagnostico.js` restaura la foto o el registro actual, la vista y la opacidad. `backend/app/api/routes/diagnostico.py` mantiene el contrato de análisis anterior y ofrece trabajos identificados por UUID. La tabla `trabajos_diagnostico`, creada por la migración `fitoscan_0004`, vincula cada trabajo al usuario y al diagnóstico guardado en la misma transacción. Una solicitud repetida con el mismo UUID recupera el estado existente. Un proceso toma un trabajo de esta ruta a la vez. Mientras analiza renueva su vigencia cada diez segundos. Tras perder el proceso, el trabajo se informa como interrumpido cuando vence la vigencia de hasta cuarenta segundos. Los resultados ya guardados siguen en el historial.
- **Flora y cultivos.** `frontend/js/chatbot.js` recupera el ID de conversación y los mensajes desde la API, guarda el borrador y detiene la captura de audio al salir. Si se vuelve durante una respuesta, consulta si esta se guardó. `frontend/js/seguimiento.js` conserva el cultivo, el borrador de ficha y tratamiento, las observaciones, la foto seleccionada y el control de comparación.
- **Clima, historial y panel.** `frontend/js/clima.js` restaura coordenadas, cultivo, la consulta guardada y la vista de mapa si Leaflet está disponible. «Nueva consulta» reinicia el módulo y «Actualizar clima» solicita datos nuevos para el punto guardado. `frontend/js/historial.js` restaura filtros y desplazamiento y mantiene los vínculos hacia actividades concretas.

En Edge para Windows se verificó que la foto reaparece al regresar desde Flora. Un trabajo en curso continuó al navegar a Mis cultivos y produjo una máscara ONNX real. La vista «Máscara» permaneció seleccionada al volver por menú y al recargar la página. El flujo preservó la conversación y el borrador de Flora, el cultivo y sus observaciones, así como las coordenadas y el pronóstico guardado. Reiniciar un diagnóstico dejó intacta la conversación. Abrir desde Historial volvió a seleccionar el diagnóstico guardado. Cerrar sesión limpió los archivos IndexedDB de esa sesión, un segundo usuario vio su propio estado vacío y el usuario inicial recuperó su registro permanente al volver a ingresar.

En una segunda prueba de Mis cultivos se restauraron la fotografía de seguimiento sin enviar, el tratamiento en borrador, las observaciones y el control de comparación. Una pestaña nueva con la misma cuenta abrió el módulo sin actividad temporal y la pestaña original conservó el cultivo.

Edge recibió coordenadas GPS emuladas tras pulsar «Usar ubicación». Al regresar desde el panel, Clima conservó las coordenadas y restauró el centro y el zoom de Leaflet.

Los contadores del servidor de prueba registraron **una invocación por proveedor de prueba** durante el recorrido de diagnóstico, chat y clima. La inferencia ONNX y el almacenamiento de los resultados se ejecutaron de verdad. La clasificación, la respuesta de Flora y el pronóstico usaron referencias controladas sobre SQLite de prueba. Se ejecutó la migración hasta `fitoscan_0004` en una base SQLite aislada. En Render queda pendiente comprobar el comportamiento sobre PostgreSQL y ante una suspensión real de la instancia. Los cambios se mantienen locales para revisión en Windows.

La suite general obtuvo 83 pruebas aprobadas. La validación puntual posterior aprobó las dos pruebas de trabajos, incluida la interrupción por vencimiento y la repetición de un UUID sin duplicar el diagnóstico.

Durante la navegación por el panel se observó un error preexistente en la generación de alertas por la referencia a `Diagnostico.fecha`. La prueba de restauración del panel y los demás módulos continuó.

## Flujo de Diagnóstico inteligente · 7 de diciembre de 2026

- **Selección.** El inicio muestra carga, cámara e instrucciones. Subir o capturar una foto lleva a una vista centrada que conserva su proporción. «Cambiar imagen» vuelve a ofrecer archivo y cámara. «Eliminar imagen» y «Reiniciar diagnóstico» limpian la selección temporal.
- **Procesamiento.** La vista de espera sustituye el formulario y usa un indicador indeterminado mientras FastAPI resuelve la solicitud. Solo hay una solicitud activa desde la interfaz. «Cancelar análisis» interrumpe la espera del navegador y devuelve la foto seleccionada. FastAPI puede completar una solicitud que ya recibió y guardarla en el historial.
- **Resultado.** La identificación, los hallazgos, la segmentación, las recomendaciones y las acciones usan el ancho del módulo. El visor muestra una sola fotografía y permite cambiar entre original, superposición y máscara. El zoom desplaza la imagen solo dentro del visor. Incluye ayuda sobre la máscara y controles de opacidad y superficie para inferencias válidas.
- **Integración.** La acción de Flora envía el ID del diagnóstico, del cual el backend recupera la versión y el porcentaje de U-Net. Seguimiento utiliza la fotografía guardada y conserva el diagnóstico original. Reiniciar elimina el ID de la URL y libera los recursos de la vista.

En Edge para Windows se verificó la carga local, el cambio y la eliminación de la foto, la captura con selección de cámara frontal y trasera mediante una fuente de vídeo simulada, y el cierre de esa fuente tras capturar. Se comprobaron la cancelación, el bloqueo de solicitudes dobles y la transición al resultado con el formulario oculto. Con una foto reservada de manzano, la inferencia ONNX real produjo **2,60 % de afectación** y un PNG que el navegador leyó con valores 0 y 255. Se verificaron las tres vistas, el zoom, la opacidad, la ayuda y el diseño a 390, 820 y 1366 píxeles.

La prueba abrió Flora desde el resultado y comprobó que su proveedor de prueba recibió el contexto generado por U-Net. FastAPI creó el seguimiento por ID de diagnóstico con HTTP 201, sin una segunda carga de la foto. Se reinició la interfaz y se volvió a abrir el registro guardado. El entorno usó una base SQLite de prueba y una clase de referencia para Gemini. La cámara física y el proveedor externo de Flora quedan pendientes de una prueba manual.

El estado «diagnóstico no concluyente» se decide antes de invocar el piloto U-Net, cuyo dominio sigue siendo manzano sano o con roya del cedro. Un segmentador general podría omitir ese filtro taxonómico cuando se validen tejido, lesión y rechazo de fotos sin plantas en un conjunto independiente. El candidato multicultivo medido abajo queda fuera de ese criterio. Los cambios de esta sesión quedan locales para revisión en Windows.

## U-Net en ONNX y evaluación multicultivo · 7 de diciembre de 2026

El aviso se mostraba cuando el diagnóstico no coincidía con las etiquetas del piloto, el modelo no cargaba o la predicción no contenía tejido. Por ejemplo, «roya del cedro» era parte del aviso, pero esa cadena sola no estaba admitida. El servicio acepta los sinónimos registrados de la misma roya y puede cotejar `Malus domestica` con el nombre científico del diagnóstico. Los diagnósticos mixtos y no concluyentes quedan fuera. La API indica por qué omitió la segmentación en el análisis recién generado.

El modelo `unet-20261206T181406Z` se convirtió a ONNX con entrada fija RGB de 128 × 128. El artefacto ocupa 1.957.592 bytes frente a los 6.140.409 bytes de Keras registrados en `origin/main`. Se verifica el SHA-256 de ONNX contra sus metadatos. FastAPI carga el motor solo al recibir un diagnóstico admitido y ejecuta una inferencia a la vez por proceso, con un hilo del motor. Conserva el original y la máscara binaria, y calcula la afectación sobre el tejido predicho. El deslizador aplica la opacidad al resaltado con contorno. El porcentaje no se convierte en un grado de gravedad sin criterios validados.

### Resultados reproducidos con los pesos ONNX

| Conjunto reservado | Fotos | IoU lesión | Dice lesión | Precisión | Recall | IoU tejido |
|---|---:|---:|---:|---:|---:|---:|
| Field-PDD, manzano con roya del cedro | 16 | 0,6332 | 0,7754 | 0,7701 | 0,7807 | 0,8151 |
| Field-PDD, soja con tizón bacteriano | 16 | 0,4770 | 0,6459 | 0,5992 | 0,7004 | 0,8746 |
| Field-PDD, trigo con roya amarilla | 16 | 0,5433 | 0,7041 | 0,6226 | 0,8101 | 0,7448 |
| Field-PDD, todas las anteriores | 48 | 0,4956 | 0,6628 | 0,6100 | 0,7255 | 0,8339 |

En PlantVillage, la mediana de lesión aparente fue 0,00 % en 16 fotos sanas de manzano y 0,05 % en 16 de soja. Sus percentiles 95 fueron 1,59 % y 0,91 %. Las fotos de Field-PDD tienen fondos naturales complejos. En el subconjunto reservado de PlantSeg se midió únicamente lesión, dado que esas anotaciones no distinguen todo el tejido del fondo.

| Prueba exploratoria PlantSeg | Fotos | IoU | Dice | Precisión | Recall |
|---|---:|---:|---:|---:|---:|
| Sarna de manzano, manchas marrones | 4 | 0,0762 | 0,1417 | 0,2434 | 0,0999 |
| Oídio de trigo, lesiones blancas pulverulentas | 2 | 0,0189 | 0,0371 | 0,2303 | 0,0202 |
| Roya amarilla de trigo | 3 | 0,2291 | 0,3728 | 0,8075 | 0,2423 |

Una foto sin plantas se rechazó con un diagnóstico de referencia no concluyente. Al ejecutar U-Net directamente sobre esa misma foto, el 17,54 % de sus píxeles se clasificó como tejido. El filtro de diagnóstico forma parte del piloto y todavía se necesita una evaluación de rechazo con más ejemplos sin plantas. [Foto de prueba de OpenCV](https://github.com/opencv/opencv/blob/4.10.0/samples/data/box.png).

### Ajuste multicultivo experimental

Se ejecutaron 10 épocas adicionales en Windows con el corpus triclase existente y los pesos previos. El mejor checkpoint quedó en `backend/runs/unet-multicultivo-ajuste-reintento`. El umbral 0,45 se seleccionó en validación. En las 48 fotos reservadas, el candidato obtuvo IoU de lesión 0,4986, Dice 0,6654, precisión 0,5996 y recall 0,7474. La soja tuvo 9,29 puntos de error absoluto medio de área y 1,01 % de falsos píxeles de lesión sobre fondo. Ambos valores exceden los criterios del piloto. En trigo, el IoU de tejido subió a 0,7616 y el error medio de área fue de 5,81 puntos porcentuales.

En 16 fotos sanas de trigo del John Innes Centre, el candidato estimó una mediana de lesión de 1,09 % y un percentil 95 de **83,29 %**, frente al máximo admitido de 8 %. En las tres fotos de roya amarilla de PlantSeg, obtuvo IoU 0,2100, Dice 0,3471, precisión 0,7659 y recall 0,2244. Se conservó el piloto de manzano como modelo activo. Las fotos sanas se probaron por separado y se descargaron únicamente para evaluación. [Long et al., trigo de campo, CC BY 4.0](https://zenodo.org/records/7573133).

La edición [PlantSeg 13762907](https://zenodo.org/records/13762907) declara CC BY-NC-ND 4.0 y la edición [17719108](https://zenodo.org/records/17719108) usada anteriormente declara CC BY-NC 4.0. Field-PDD también declara CC BY-NC 4.0. El repositorio de PlantSeg publica código y resultados de referencia, sin una U-Net triclase con licencia de pesos verificada para este contrato. Los pesos del piloto proceden del entrenamiento local descrito abajo y el ONNX conserva el alcance no comercial. La ampliación a otras lesiones requiere máscaras alineadas de fondo, tejido sano y lesión, y conjuntos separados por planta y sesión, con fotos sanas y sin plantas. Se puede entrenar con el entorno local gratuito existente.

El archivo local de PSNC tiene licencia CC BY 4.0 y ofrece máscaras de tejido y de lesión para cercosporiosis en remolacha y roya marrón en centeno en carpetas distintas. La auditoría por nombre encontró cero coincidencias en ambos cultivos. Antes de combinarlas como máscaras triclase habría que confirmar que la foto y la geometría coinciden. [PSNC, Zenodo 14707857](https://zenodo.org/records/14707857) · [Repositorio de PlantSeg](https://github.com/tqwei05/PlantSeg).

### Verificación en Windows y preparación de Render

En Windows, FastAPI con SQLite aislada registró **118,2 MiB al arrancar y 148,5 MiB de pico** tras cuatro solicitudes con fotos reales. Las dos peticiones que generaron máscaras tardaron 0,39 y 0,24 s. En Edge se verificaron las tres vistas y la opacidad con los PNG generados por ONNX para manzano con roya (2,60 %) y una hoja de referencia sana (1,51 % de lesión aparente). La prueba usó diagnósticos de referencia en lugar de invocar Gemini. Soja y trigo quedaron sin máscara persistida en ese flujo.

La suite local pasó 82 pruebas. La prueba de integración de Flora usa el ID explícito del diagnóstico, igual que el enlace de la aplicación.

Para reproducir las métricas desde `backend`, copiar `disease_segmentation.onnx` y `segmentation_metadata.json` a `runs/unet-onnx-piloto` y ejecutar:

```powershell
.venv-unet/Scripts/python.exe -m ml.segmentation.evaluate_segmentation --onnx --modelo runs/unet-onnx-piloto --datos dataset/segmentation-field-balanced --sanas dataset/unet-sources/healthy-plantvillage
```

Antes de desplegar, revisar e incluir juntos los cambios de código, `requirements.txt`, ONNX y sus metadatos. El servicio puede mantener el comando de arranque de producción con un solo worker. Existe una rueda de ONNX Runtime para CPython 3.11 en Linux x86-64. La API pública respondió HTTP 200 en OpenAPI, pero la versión del modelo cargado se comprueba con una sesión en `/api/diagnostico/estado`. En una instancia de Render todavía falta medir el arranque en frío, la latencia y el pico de memoria con PostgreSQL de producción. En el plan gratuito PostgreSQL conserva los datos del diagnóstico, mientras que las fotos y máscaras guardadas en disco pueden perderse cuando la instancia reinicia, se suspende o se vuelve a desplegar. [ONNX Runtime 1.20.1](https://pypi.org/project/onnxruntime/1.20.1/) · [Disco efímero de Render](https://render.com/docs/free#local-files-lost-on-redeploy).

## Entrenamiento local de U-Net · 6 de diciembre de 2026

Se instaló un entorno independiente `backend/.venv-unet` con Python 3.12.13, TensorFlow 2.17.0, Keras 3.6.0 y NumPy 1.26.4. El entorno funcional original de Python 3.14 se conserva. El intérprete que usa el entorno nuevo reside en `.unet-tools/python`. La máquina dispone de 12 procesadores lógicos, 23,84 GiB de RAM, una GTX 1650 de 4 GiB y cerca de 910 GiB libres en D al iniciar. El entrenamiento se ejecutó por CPU en Windows. Keras se fijó tras reproducir una incompatibilidad de checkpoints (`NoneType copy mode not allowed`) con su versión más reciente y NumPy 1.26.

- **PlantSeg.** Se priorizó la edición del artículo, Zenodo 17719108, CC BY-NC 4.0. El ZIP solicitado originalmente, 13762907, corresponde a una edición anterior de 3,04 GB bajo CC BY-NC-ND 4.0. Se descargó y verificó por CRC un subconjunto de 114 pares oficiales de manzano, soja y trigo, usando las particiones originales de PlantSeg. Sus máscaras son de lesión. El preentrenamiento supervisó la salida de lesión sin asignar el resto de los píxeles a fondo o tejido sano. [Edición utilizada](https://zenodo.org/records/17719108) · [Edición anterior](https://zenodo.org/records/13762907).
- **Field-PDD.** Se importaron 240 pares de campo con fondo, tejido sin lesión y lesión, 80 por cultivo. La separación fija fue 156 de entrenamiento, 36 de validación y 48 de prueba. Se conservó el ZIP original y se recodificaron sus tres valores monocromáticos a 0, 1 y 2. Se verificó ausencia de coincidencias con pHash a distancia de Hamming ≤6 entre particiones de Field-PDD y con el subconjunto PlantSeg. El dataset se publica bajo CC BY-NC 4.0. [Field-PDD](https://www.kaggle.com/datasets/alexzcheny/testdataset) · [Artículo del conjunto](https://www.mdpi.com/2077-0472/15/6/583).
- **Prueba de hojas sanas.** Se reservaron 32 fotografías de PlantVillage, 16 de manzano y 16 de soja. Se usan para medir falsos positivos de lesión en hojas sanas, con la limitación de que son capturas de laboratorio. [PlantVillage](https://github.com/spMohanty/PlantVillage-Dataset).

Criterios para activar un piloto local por cultivo en la evaluación final: IoU de lesión ≥0,45, IoU de tejido ≥0,75, lesión en fondo ≤1 % de píxeles de fondo, error absoluto medio de área ≤8 puntos porcentuales y percentil 95 de lesión aparente en fotos sanas ≤8 %. Solo se considerará el dominio de enfermedad evaluado por cultivo.

### Preentrenamiento medido

U-Net de 128 × 128 y 8 filtros base, con 66/24/24 imágenes de PlantSeg y 12 épocas. En prueba reservada, IoU 0,3215, Dice 0,4865, precisión 0,3455 y recall 0,8220. El checkpoint se guardó en la época 9, con pérdida de entrenamiento 1,5009 y de validación 1,6157. Los valores, curvas y pesos están en `backend/runs/plantseg-128`.


### Ajuste final y piloto activo

El ajuste triclase usó sucesivamente Field-PDD, la pérdida combinada con Dice y 51 hojas sanas admitidas tras comprobar la alineación entre las variantes de color y segmentada de PlantVillage. La versión final conservó 198/45/48 pares totales de entrenamiento/validación/prueba. Se usó Early Stopping y se guardó el checkpoint por IoU de validación. En la mejor época (20), la pérdida de entrenamiento fue 0,4440 y la de validación 0,4470. El umbral de lesión 0,55 se eligió usando el conjunto de validación.

| Cultivo, 16 fotos de campo por grupo | IoU lesión | IoU tejido | Fondo marcado como lesión | Error medio de área |
|---|---:|---:|---:|---:|
| Manzano | 0,6332 | 0,8151 | 0,02 % | 0,50 pp |
| Soja | 0,4770 | 0,8746 | 0,79 % | 9,32 pp |
| Trigo | 0,5433 | 0,7448 | 0,66 % | 5,35 pp |

En Manzano, Dice 0,7754, precisión 0,7701 y recall 0,7807. En 16 fotos sanas de manzano, la mediana de lesión aparente fue 0,00 % y el percentil 95 fue 1,59 %. Se mantiene el resultado medido, incluso si quedan falsos positivos pequeños. Las métricas se guardaron en `backend/runs/unet-plantseg-field-sanas/metrics/segmentation_metrics.json`.

Solo se activó el piloto local de manzano para la roya del manzano y hojas sanas. Soja superó el margen de error del área, y trigo quedó por debajo del criterio de IoU de tejido y carecía de su prueba sana de referencia. Los pesos `disease_segmentation.keras` (6.140.409 bytes) y los metadatos de `unet-20261206T181406Z` están en `backend/app/services/models`. El lanzador utiliza el entorno compatible en presencia de los dos artefactos y conserva el entorno original.

### Prueba local con inferencia real

Se ejecutó `iniciar_fitoscan.bat` y se comprobó que el servidor habitual informó la versión cargada. La API generó y guardó una superposición y una máscara binaria para una foto de manzano con roya (2,60 %) y una hoja etiquetada como sana (1,51 % estimado), usando los pesos reales y las clases de referencia para evitar invocar Gemini. En Edge, sobre `localhost:5501`, se reabrieron ambos diagnósticos persistidos, se probaron las tres vistas y la opacidad. Mis cultivos recuperó el porcentaje inicial y el mismo archivo de superposición a partir del diagnóstico. Se verificó que el contexto de Flora incluya la versión y el porcentaje almacenados. Pasaron 36 pruebas de regresión de segmentación, autenticación, seguimiento y recuperación. [Captura local del piloto](capturas/unet-piloto-manzano.png).

Las descargas completas y los subconjuntos quedan en `backend/dataset/unet-sources`. Los derechos publicados para PlantSeg y Field-PDD son CC BY-NC 4.0. Esta verificación se hizo localmente.

## Integración previa al entrenamiento · Análisis de zonas afectadas con U-Net

- **Auditoría.** La U-Net existente está en `backend/ml/segmentation/unet.py`. Los scripts de preparación, entrenamiento y evaluación ya existían. La interfaz anterior retornaba sin mostrar la sección cuando el resultado venía del método por color. En esta instalación hay **0 imágenes, 0 máscaras y 0 pares anotados** bajo `backend/dataset/segmentation`. Faltan `disease_segmentation.keras` y `segmentation_metadata.json`. El backend usa Python 3.14.7 y allí no están instalados TensorFlow ni Keras. El TensorFlow 2.17.0 fijado por el proyecto dispone de paquetes Windows x64 para Python 3.12. [Distribución de TensorFlow para Windows](https://pypi.org/project/tensorflow-intel/2.17.0/).
- **Diagnóstico e Historial.** La sección **Análisis de zonas afectadas** aparece entre los hallazgos y las recomendaciones. Si falta un modelo validado, muestra su estado y deja disponibles los demás resultados. Con una salida válida muestra porcentaje sobre tejido visible, complemento, versión, barra, imagen original, máscara y superposición roja con ajuste de opacidad. La máscara binaria y la superposición se guardan en archivos separados y se recuperan por ID, sin inferir de nuevo. Los resultados históricos conservan su método y versión registrados.
- **Mis cultivos.** El expediente recupera las superposiciones inicial y reciente. Para calcular una variación se exige que se confirme la misma hoja con encuadre e iluminación similares, y que ambos diagnósticos correspondan a la misma planta y versión U-Net con máscaras binarias. Las comparaciones sin evidencia compatible quedan como **No concluyente**. La migración aditiva es `fitoscan_0003`.

### Datos para entrenar

- PlantSeg, en la publicación revisada, ofrece imágenes de campo, máscaras PNG de lesión y una división 70/10/20 bajo CC BY-NC 4.0. Sus máscaras de lesión requieren anotación adicional del contorno vegetal visible en esas mismas imágenes para distinguir fondo y tejido sano. La revisión de las licencias individuales de las imágenes y de sus versiones se conserva con el manifiesto de preparación. [Publicación con datos y licencia de PlantSeg](https://pmc.ncbi.nlm.nih.gov/articles/PMC12891534/).
- El conjunto LGCBM publica 93 fotografías de campo con máscaras binarias de lesión bajo CC BY 4.0. Su publicación describe esas imágenes como parte de la evaluación de PlantDoc. Pueden aportar una comprobación externa de la lesión tras descartar solapamientos y anotar el tejido visible en esos mismos archivos. [Ficha de LGCBM](https://data.mendeley.com/datasets/yhcvxwdnxn/1).

### Procedimiento local

1. Usar Python 3.12 x64 en un entorno de entrenamiento separado. Desde `backend`, ejecutar `py -3.12 -m venv .venv-unet` y `.venv-unet\Scripts\python.exe -m pip install -r requirements.txt`.
2. Preparar fotografías de hojas con máscaras PNG monocanal alineadas al píxel y sin compresión con pérdida. Usar 0 para fondo, 1 para tejido sin lesión y 2 para lesión. Guardar los pares con el mismo nombre base en `dataset/segmentation/images` y `dataset/segmentation/masks`. Incluir hojas sanas, lesiones y fondos representativos de cada dominio de uso.
3. Crear `dataset/segmentation/pares.csv` con columnas `imagen,grupo,planta,split`. Agrupar por planta física, sesión y duplicados o variantes de una misma captura. Asignar cada grupo completo a `train`, `validation` o `test`. La preparación rechaza grupos e imágenes idénticas compartidos entre conjuntos. Revisar también duplicados visuales o recortes de una misma fuente antes de congelar la división.
4. Ejecutar `python -m ml.segmentation.prepare_segmentation_dataset` en el entorno del paso 1. Entrenar con `python -m ml.segmentation.train_segmentation --size 128 --filtros-base 8 --batch 4 --epochs 40 --salida runs/unet-hojas-v1`. El aumento geométrico se aplica en sincronía solo al conjunto de entrenamiento. Se guardan el mejor checkpoint, las curvas de pérdidas y las métricas reales de IoU, Dice, precisión y recall en tejido y lesión sobre el conjunto reservado.
5. Revisar los resultados globales y por planta, incluida la representatividad de las capturas y los casos sin lesión. Tras validar el modelo, registrar en `plantas_validadas` únicamente los nombres de planta aceptados en esa versión, tal como los devuelve el diagnóstico. Copiar juntos `disease_segmentation.keras` y `segmentation_metadata.json` a `backend/app/services/models` y reiniciar el backend. La API deja el modelo inactivo mientras no tenga pesos, métricas y un dominio validado.

### Verificación

La migración se ejecutó en una base SQLite de prueba y las dos columnas se comprobaron en la base activa. La auditoría del conjunto real se detuvo por falta de pares y el entorno instalado no puede cargar la versión fijada de TensorFlow. No se ha realizado entrenamiento ni inferencia con pesos de producción. La suite obtuvo 65 pruebas aprobadas y 2 omitidas. Los ensayos controlados comprobaron el cálculo sobre tejido vegetal, la máscara, el color de superposición, su persistencia y la comparación solo con datos compatibles. El frontend activo se verificó en Edge en `localhost:5501`, con carga PNG, cámaras frontal y trasera simuladas, visualización móvil, controles y reapertura con respuestas controladas. En Mis cultivos se verificaron ambas imágenes segmentadas y el estado no concluyente con respuestas controladas. La cámara física y la calidad de segmentación del modelo entrenado quedan pendientes.

## Historial recuperable y expedientes de cultivo · 6 de diciembre de 2026

- **Historial.** Todos reúne Diagnósticos, Flora y Clima. Las tarjetas se pueden abrir completas, tienen fecha, resumen y miniatura cuando hay fotografía. El buscador y los grupos por fecha permiten localizar actividades. El Panel principal enlaza las más recientes y actualiza sus indicadores con los cambios de cultivo, también entre pestañas.
- **Diagnósticos.** La fotografía, la segmentación disponible y los resultados se guardan y se recuperan por ID autenticado. Flora recibe el contexto guardado del diagnóstico. El inicio de un cultivo reutiliza el diagnóstico y la foto, y devuelve el mismo expediente ante un reintento. Los registros antiguos sin archivos conservan el texto y muestran qué imágenes faltan.
- **Flora.** Cada conversación reúne sus turnos por identificador y usuario. La API recupera la conversación completa y reenvía a Flora los turnos recientes y el contexto guardado al continuar. Las conversaciones antiguas recuperan los mensajes disponibles y muestran un aviso si el vínculo o contexto original nunca se guardó.
- **Clima.** Se guardan las condiciones, coordenadas, ubicación, cultivo, pronóstico, evaluación y recomendaciones. Reabrir repone el mapa y el marcador usando el registro. **Actualizar clima** consulta Open-Meteo y guarda otra consulta, conservando la anterior.
- **Mis cultivos.** El expediente reúne diagnóstico, fotografías, comparación, tratamientos, seguimiento, clima asociado, notas y próxima revisión. **Guardar cambios** actualiza el ID original. **Eliminar cultivo** pide confirmación con el nombre y archiva el expediente. **Cultivos archivados** permite restaurarlo con sus tratamientos, observaciones y fotos. La actualización integra seguimientos del esquema anterior con su diagnóstico original y reutiliza las fotos existentes.
- **Datos.** Migración aditiva de Alembic `fitoscan_0002` y compatibilidad de arranque con la base instalada. Los endpoints de tratamientos y seguimientos siguen disponibles. Los recursos recuperables y las operaciones de archivo comprueban la titularidad.

### Pruebas ejecutadas

- **Servidor habitual.** Frontend en `http://localhost:5501` y API en `http://localhost:8000`. Dos sesiones de prueba verificaron HTTP 404 al intentar acceder a un diagnóstico, su fotografía, una conversación, una consulta climática o un cultivo de otro usuario, y al intentar archivar ese cultivo. Iniciar dos veces desde el mismo diagnóstico devolvió el mismo ID. Se guardó un tratamiento mediante la API.
- **Edge.** Se verificaron el buscador, las cuatro pestañas, las tarjetas completas y el historial móvil. Se abrió un diagnóstico de prueba con imagen y segmentación guardadas, se siguió su vínculo al cultivo, se guardaron nombre, coordenadas y observaciones, se canceló una eliminación y se archivó y restauró el expediente. Un segundo panel actualizó su total al archivar y restaurar desde otra pestaña.
- **Clima en vivo.** Open-Meteo devolvió un pronóstico para Lima. La reapertura recuperó las coordenadas, el marcador de Leaflet, el cultivo y la evaluación. Actualizar con el mismo punto generó otro ID y la consulta anterior siguió disponible.
- **Persistencia.** Se cerró y reinició Edge con el mismo perfil de prueba. Se volvieron a abrir el cultivo con las observaciones guardadas, la conversación con sus turnos en orden y la consulta climática original.
- **Backend.** La suite completa obtuvo **66 pruebas aprobadas y 2 omitidas** por TensorFlow ausente. La migración a `fitoscan_0002` se ejecutó en una base SQLite de prueba. La creación de diagnósticos y la continuación de Flora con el mismo ID y contexto se comprobaron con respuestas controladas para evitar cargos. En el navegador se usaron registros de prueba para la reapertura de esos dos módulos. La inferencia nueva y la generación de Gemini en vivo, así como las cámaras físicas, quedan pendientes de comprobación.

## Verificación del servidor que usa el usuario, puerto 5501

Se identificaron dos procesos simultáneos de `frontend/server.py`, en 5500 y 5501. Las líneas de comando apuntaban al mismo `D:\sistema_fitoscan_chatbot_corregido\sistema_fitoscan\frontend`. Al comenzar esta revisión, 5501 ya entregaba la versión 16. La verificación anterior se había hecho contra 5500, un origen distinto en el navegador. El lanzador buscaba un puerto libre aun con otra instancia propia en marcha. No hay evidencia suficiente para atribuir la vista antigua de la sesión original a un caché específico.

El lanzador ahora identifica y reutiliza una instancia de la misma instalación, con prioridad para 5501, y usa 5501 primero para un arranque nuevo. Se reinició únicamente 5501 y se ejecutó `iniciar_fitoscan.bat`. Confirmó la URL en 5501 y reutilizó la API del puerto 8000. El HTML de diagnóstico, clima y seguimiento, sus scripts y la hoja CSS se compararon byte a byte con el disco. Todas las respuestas devolvieron HTTP 200 con revalidación de caché.

En Mis cultivos se añadieron botones explícitos de subida y cámara en la imagen inicial y en los registros posteriores. La captura muestra vídeo, guarda una vista previa y libera el dispositivo. Usa el flujo de envío que ya existía.

En Edge se abrieron las tres páginas en `http://localhost:5501`. Se comprobaron los controles de diagnóstico y las dos cámaras de cultivos con dispositivo simulado y sesión de prueba, así como el mapa real, las teselas, el movimiento del marcador, la búsqueda de Cusco y la distribución climática en escritorio y móvil. El pronóstico procedió de Open-Meteo en vivo y el botón GPS usó coordenadas emuladas. Las capturas se guardaron en `docs/capturas/puerto-5501/`.

## Actualización de diagnóstico y clima

El lanzador usa las carpetas `frontend/` y `backend/` junto al propio `.bat`. Se verificaron los procesos que sirven este proyecto en los puertos 5500 y 8000. Se reinició únicamente el frontend para aplicar revalidación HTTP en HTML, CSS y JavaScript. Diagnóstico y clima cargan CSS y scripts de versión 16. Uvicorn recargó los cambios de la API en el puerto 8000.

- **Diagnóstico.** Dos tarjetas de entrada visibles, vista previa, carga por selección o arrastre y captura con revisión, repetición y confirmación. Se libera la cámara al capturar, cerrar o salir de la página. Ambas entradas usan el endpoint original. Los hallazgos visuales de Gemini se distinguen de la interpretación del CNN. Se presenta área afectada cuando el servicio indica segmentación U-Net. El enlace a Flora conserva el ID del diagnóstico.
- **Seguimiento desde diagnóstico.** La API vincula el registro original y la foto mediante una referencia firmada de dos horas, asociada al usuario, al tipo de imagen y a sus bytes. Se conserva la foto y la información del diagnóstico sin volver a inferir. El diagnóstico por imagen guarda el método y el área en la base, pero el gráfico de superposición es temporal en ese flujo.
- **Clima.** Mapa Leaflet visible con calles de OpenStreetMap, zoom, selección manual y marcador arrastrable. La búsqueda consulta la API de geocodificación de Open-Meteo. El formulario conserva entrada manual y solicita GPS al pulsar el botón. Se añadieron tarjetas de sensación térmica, probabilidad de precipitación, máximas, mínimas, altitud, radiación e índice UV. Se muestra la hora del proveedor y la consulta.
- **Evaluación climática.** Se incluyeron perfiles térmicos de [tomate](https://yardandgarden.extension.iastate.edu/faq/my-tomato-plants-are-flowering-arent-setting-fruit-why) y [pimiento](https://extension.umn.edu/garden-and-home/yard-and-garden/gardening-in-minnesota/growing-peppers) para la etapa que indica cada fuente. El pronóstico corto orienta la evaluación. Los demás cultivos muestran información insuficiente y mantienen sus alertas meteorológicas.

### Verificación de esta actualización

- Backend. **65 pruebas aprobadas y 2 omitidas** por TensorFlow ausente. La prueba nueva comprueba la reutilización del diagnóstico, el rechazo de una foto distinta y el aislamiento entre usuarios.
- Clima. Se ejecutó la ruta FastAPI con autenticación de prueba y una consulta real a Open-Meteo con coordenadas públicas de Cusco. Respondió HTTP 200 con sensación térmica y cinco días de pronóstico.
- Edge. Pruebas en la página servida por el frontend activo, con medidas de escritorio de 1440 × 1000 y móviles de 390 × 844. Se comprobó carga de archivo, captura, repetición, confirmación y liberación del dispositivo con cámara simulada. El motor de diagnóstico y la sesión se sustituyeron por respuestas controladas para validar la interfaz. Se comprobó el mapa real con teselas, selección, arrastre y búsqueda en vivo. La prueba del botón GPS usó coordenadas emuladas de Cusco. Queda pendiente una prueba con sensor y permisos físicos.
- Las capturas de esta verificación están en `docs/capturas/`.

## 4 de diciembre de 2026

La carpeta de trabajo y su padre no contienen un directorio `.git` detectable y Git no está en el PATH. Los archivos `.bak-*` permitieron revisar cambios anteriores en el lanzador, el servidor local, el panel, el chat y el avatar. La autoría y la secuencia completa de cambios siguen sin confirmación.

Se respaldaron 162 entradas del proyecto, incluidos los archivos locales de configuración, el VRM, los recursos gráficos, las imágenes registradas y una instantánea consistente de SQLite obtenida con su API de respaldo. Se verificaron el CRC del ZIP y `PRAGMA integrity_check`. El respaldo quedó fuera del árbol servido por el frontend, en `%TEMP%\fitoscan-respaldo-u5sp93m6\fitoscan.zip`. Contiene información privada. La inspección de solo lectura confirmó que la base local ya incluye los campos de la ficha de cultivo, las coordenadas y las tablas de seguimiento y alertas. Esta sesión reutiliza esas columnas.

| Apartado | Estado y siguiente trabajo |
| --- | --- |
| 1. Flora 3D | Ajustados el plano cercano, la distancia mínima al rostro y el encuadre horizontal del acercamiento. Desactivados el recorte por volumen estático de las mallas esqueléticas y las sombras recibidas por el avatar. El VRM conserva sus materiales MToon, con máscaras para cara y cabello y mezclado alfa para partes del ojo y cejas. Pendiente reproducir el defecto en WebGL y comprobar escritura, escucha, expresiones, baile y regreso tras los 60 segundos. |
| 2. Interfaz | Se conservaron la interfaz y el diseño responsivo existentes. Se añadieron controles de captura, comparación y ficha. Pendiente una auditoría visual, de contraste y navegación por teclado en varios tamaños. |
| 3. Panel | Se corrigieron los conteos para respetar el estado fitosanitario guardado y distinguir cultivos registrados de seguimientos históricos. Pendientes tratamientos activos, pendientes de revisión, gráficos y recomendaciones personalizadas. |
| 4. Captura y carga | Implementados cámara bajo demanda, preferencia trasera, vista previa, guía, captura repetible, liberación del dispositivo, comprobación de resolución y advertencias orientativas de luz y nitidez. La cámara y la carga usan el mismo endpoint. Pendiente prueba con cámara física y permisos. |
| 5. Resultados | Se añadió fecha y enlace al diagnóstico exacto en Flora. La pantalla conserva explicación, recomendaciones y segmentación rotulada como aproximada cuando corresponde. Pendientes agente causal y síntomas estructurados, y el vínculo desde un diagnóstico guardado al registro inicial de cultivo. |
| 6. CNN | El pipeline existente separa entrenamiento, validación y prueba, usa transfer learning y archiva versiones. La auditoría encontró tres filas y cero imágenes válidas. No hay pesos CNN en el directorio de modelos ni TensorFlow en el entorno activo. Pendientes datos, verificación de separación por origen y entrenamiento real. |
| 7. U-Net | El pipeline existente normaliza, divide y aumenta pares. Se añadió el historial a los metadatos y se evalúa el checkpoint guardado sobre el conjunto de prueba. Auditoría con cero pares y mínimo configurado de 30. Pendientes máscaras reales, entorno TensorFlow, ejecución y evaluación. |
| 8. Cultivos | Ficha editable con nombre, variedad, fecha de siembra, estado, ubicación y coordenadas guardadas. Búsqueda, filtro y orden en la lista existente. Captura mediante selector nativo cuando el dispositivo la ofrece. Pendientes etapa, altitud persistida y alta desde diagnóstico existente. |
| 9. Seguimiento | Añadidos comparador deslizante y selector de cámara. Los cambios porcentuales se calculan solo para pares con U-Net. La línea de tiempo, las imágenes lado a lado y el historial ya existían. Pendientes gráfica temporal, fecha de revisión, alertas y validación de comparabilidad de las fotografías. |
| 10. Tratamientos | Se conservan el registro, costos, dosis, observaciones y resultados existentes. Pendientes vigencia, frecuencia, unidad, próxima revisión y fotos asociadas. |
| 11. Mapa y GPS | Selector Leaflet con OpenStreetMap en clima y ficha de cultivo, marcador, zoom, punto manual y GPS bajo demanda. Las coordenadas manuales siguen disponibles si falla el mapa. Pendientes búsqueda de localidades, vista con varios cultivos y comprobación en navegador de teselas y permisos. |
| 12. Clima | Añadidos viento visible, elevación estimada, UV, radiación solar y riesgo orientativo de helada. La caché conserva la hora de consulta del proveedor. Cada ficha con coordenadas abre el pronóstico de su cultivo. Falta verificación con el proveedor en vivo. |
| 13. Aptitud | Pendiente incorporar perfiles de especies con fuentes y criterios de clima, agua y suelo. |
| 14. Flora contextual | Un diagnóstico explícito se recupera filtrando por propietario y se mantiene el contexto previo en el chat general. Conversaciones de diagnóstico separadas en el frontend. Pendientes contexto de tratamientos, seguimiento, clima y recuperación de fuentes agrícolas. |
| 15. MLOps | Existen auditorías de datos y versionado CNN. Pendientes registro de experimentos, reglas de aprobación y promoción, detección de deriva y regresión sobre modelos reales. |
| 16. Base de datos | Respaldo e inspección completados. Sin cambio de esquema. Pendiente revisar migraciones de instalaciones anteriores a los campos actuales de la ficha. |
| 17. Seguridad y rendimiento | Lectura acotada a 10 MB más un byte en diagnóstico, verificación de propiedad en chat, coordenadas validadas como par, textos climáticos escapados y mapa cargado al abrir el selector. Pendientes auditoría del presupuesto WebGL y pruebas móviles. |
| 18. Verificación | La comprobación automatizada cubre backend y sintaxis de scripts. Pendientes sesión visual del avatar, cámara, GPS, proveedor externo y ejecución del lanzador interactivo. |

### Archivos de esta sesión

- Frontend. `diagnostico.html`, `chatbot.html`, `dashboard.html`, `seguimiento.html`, `clima.html`, `css/styles.css` y los scripts `api.js`, `chatbot.js`, `diagnostico.js`, `seguimiento.js`, `clima.js`, `mapa-ubicacion.js`, `panel.js`, `flora-avatar-3d.js` y `flora-avatar-camera.js`.
- Backend. Rutas de diagnóstico, chat, panel y seguimiento, esquemas de actividad, chat y clima, servicios de seguimiento y clima, entrenamiento de segmentación y pruebas de diagnóstico/chat, seguimiento y clima.
- Documentación. `README.md` y este registro.

### Pruebas ejecutadas

- Suite de backend con `pytest -q -p no:cacheprovider --tb=short`. 64 aprobadas y 2 omitidas por TensorFlow ausente.
- Comprobación de sintaxis de nueve scripts con el motor JavaScript instalado con VS Code.
- HTTP 200 por IPv4 e IPv6 para las páginas de diagnóstico, seguimiento, clima y el script del mapa mediante `frontend/server.py`.
- Auditorías de clasificación y segmentación ejecutadas con `ml.dataset_quality`. Ambos conjuntos resultaron insuficientes.

### Reproducción y próxima sesión

Desde `backend/`, ejecutar `python -m ml.dataset_quality clasificacion` y `python -m ml.dataset_quality segmentacion`. Colocar las fotos etiquetadas de clasificación en `dataset/images/` con su CSV y los pares anotados de segmentación en `dataset/segmentation/images/` y `dataset/segmentation/masks/`. Mantener fotos de la misma planta o sesión fuera de conjuntos diferentes y revisar duplicados antes de entrenar. Tras aprobar ambas auditorías y habilitar un entorno compatible con TensorFlow, ejecutar `python -m ml.train` y `python -m ml.segmentation.train_segmentation`. Evaluar los modelos archivados en los conjuntos de prueba antes de activar su uso.

El siguiente paso es abrir FitoScan con `iniciar_fitoscan.bat`, reproducir los acercamientos de Flora durante escritura y escucha y observar el retorno de una actividad autónoma. Probar luego una captura real y una ubicación manual y GPS para confirmar la integración en navegador.
