# Progreso de FitoScan IA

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
