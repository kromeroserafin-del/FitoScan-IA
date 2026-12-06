# FitoScan — Sistema Web Inteligente para Identificación de Enfermedades en Plantas

Sistema completo compuesto por un frontend web responsive, un backend en FastAPI (listo para conectar),
un módulo de Deep Learning (CNN con TensorFlow/Keras + OpenCV) y una API de IA generativa para el chatbot agrícola.

## Arquitectura

```
Usuario
  │
  ▼
Frontend FitoScan (HTML5 / CSS3 / JS)
  │
  ▼
Backend FastAPI (REST + JWT)
  │
  ├──────────────┬───────────────
  ▼              ▼
API IA        Modelo CNN
(Chatbot)     (Deep Learning + OpenCV)
  │              │
  └──────┬───────┘
         ▼
     PostgreSQL
```

## Estructura del repositorio

```
frontend/          Interfaz web (login, dashboard, diagnóstico, chatbot, seguimiento, historial)
backend/            API FastAPI (auth JWT, usuarios, diagnóstico, chatbot, seguimiento, historial, admin)
  app/core/         Configuración y seguridad (JWT, hashing)
  app/db/           Conexión SQLAlchemy a PostgreSQL
  app/models/       Modelos ORM (Usuario, Planta, Diagnóstico, Chat, Seguimiento, Tratamiento)
  app/schemas/      Esquemas Pydantic
  app/services/     Servicios: procesamiento de imagen (OpenCV), CNN (TensorFlow/Keras), IA generativa
  app/api/routes/   Endpoints REST
database/schema.sql Script SQL de creación de tablas en PostgreSQL
```

## ▶️ Cómo encender FitoScan y el chatbot (Windows)

1. **Consigue una clave de IA gratis** (solo la primera vez):
   - Entra a https://aistudio.google.com/apikey con tu cuenta de Google → **Create API key** → copia la clave (empieza con `AIza...`).
   - Abre `backend/.env` con el Bloc de notas y pégala en la línea `AI_API_KEY=` (sin espacios ni comillas). Guarda.
   - Alternativa gratis: Groq (https://console.groq.com/keys). En `backend/.env` hay un bloque comentado listo para usarlo.
2. **Doble clic en `iniciar_fitoscan.bat`**. El navegador abre la dirección que muestra la ventana
   (normalmente `http://localhost:5500`). Si ese puerto está ocupado, el lanzador busca uno libre
   entre 5500 y 5599 sin cerrar otros procesos. El frontend se sirve desde `frontend/` en IPv4 e
   IPv6 de loopback; el backend FitoScan se reutiliza si ya responde en el puerto 8000.
3. Regístrate en **Crear cuenta** (o inicia sesión con tu correo/usuario). El usuario `admin` / `admin123` se crea solo la primera vez (cámbialo en `backend/.env`).
4. Entra a **Chatbot agrícola** (Flora) y pregunta lo que quieras.

### Si el chatbot muestra un aviso

| Aviso | Qué hacer |
|---|---|
| "No me puedo comunicar con el servidor de FitoScan" | El backend está apagado: ejecuta `iniciar_fitoscan.bat` y deja la ventana abierta. |
| "El asistente de IA todavía no está configurado" | Falta la clave en `AI_API_KEY` de `backend/.env`. Pégala y reinicia el .bat. |
| "La clave de la IA no es válida" | La clave está mal copiada o fue borrada. Crea otra y reemplázala. |
| "Se alcanzó el límite de uso gratuito" | Espera un minuto y vuelve a preguntar. |
| "El modelo de IA no está disponible" | Cambia `AI_MODEL` en `backend/.env` por otro modelo del proveedor. |

Los detalles técnicos de cada error aparecen en la ventana negra del servidor.

## Frontend

Páginas: `index.html`, `registro.html`, `recuperar.html`, `dashboard.html`, `diagnostico.html`, `chatbot.html`, `seguimiento.html`, `historial.html`.
Todo el frontend es estático y consume la API vía `fetch` (ver `frontend/js/api.js`). Las páginas internas exigen sesión y todos los datos vienen de la base de datos del usuario autenticado.

Para apuntar el frontend a tu backend, edita `frontend/js/config.js` (`API_BASE_URL`).

## Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

La API queda disponible en `http://localhost:8000`, con documentación interactiva en `/docs`.

## Flujo de diagnóstico

```
Imagen → OpenCV (preprocesado) → Modelo de PLANTA (EfficientNet/MobileNet)  → especie + confianza
                               → Modelo de ENFERMEDAD (EfficientNet/MobileNet) → enfermedad + confianza
→ umbrales (0.70) → [fallback visual externo opcional si la planta es desconocida]
→ gravedad (área foliar afectada) → guardar historial → Flora explica (no decide)
```

No hay resultados simulados. Sin modelos entrenados, `POST /api/diagnostico/analizar` responde 503.
Con confianza de planta < `UMBRAL_PLANTA` → "Planta no reconocida"; con confianza de enfermedad
< `UMBRAL_ENFERMEDAD` → "Enfermedad no determinada". En ambos casos se pide una imagen más clara.

### Seguimiento de cultivo

El módulo inicia un proceso independiente: `POST /api/seguimiento/iniciar` analiza la imagen inicial y crea
el seguimiento sin seleccionar ni importar un diagnóstico anterior. Luego se agregan imágenes con
`POST /api/seguimiento/{id}/registro` y tratamientos con `POST /api/seguimiento/{id}/tratamiento`.
`GET /api/seguimiento/` lista los procesos propios y `GET /api/seguimiento/{id}` devuelve su comparación,
recomendación actual y línea de tiempo. Las imágenes, guardadas en `backend/uploads/seguimientos/` con
nombres aleatorios, solo se sirven mediante la ruta autenticada
`GET /api/seguimiento/{id}/imagen/{inicial|id_registro}`.

La evolución compara cada imagen con el registro anterior (t0 vs t1 vs t2…). Si ambos registros tienen un
porcentaje de área afectada calculado con U-Net, se compara el área (cambio ≥ 5 puntos
porcentuales); en los demás casos se compara la gravedad. La estimación por color se muestra como referencia.
Resultados: **Mejorando**, **Sin cambios significativos**,
**Empeorando**, **Saludable** y **No concluyente**. Las máscaras se sirven en
`GET /api/seguimiento/{id}/mascara/{inicial|id_registro}`. El diagnóstico procede del motor visual; Flora no
inventa ni decide enfermedades. Historial incluye cada imagen y cada tratamiento, y el panel muestra
seguimientos realizados, plantas en mejora y plantas en observación a partir del backend.

### Nuevas capacidades de IA (supervisadas)

- **Segmentación de lesión (U-Net)** con % de área afectada: `backend/ml/segmentation/`. Hasta entrenarla se usa una
  heurística de color marcada como aproximada; **pendiente de entrenamiento** (requiere dataset con máscaras).
- **Intenciones de Flora** (TF-IDF + LogisticRegression + joblib): Usuario → FastAPI → intención + confianza →
  contexto agrícola → Gemini → respuesta. Modelo entrenado con un corpus pequeño; ver métricas en `docs/modelos_ia.md`.
- **Revisión de calidad del dataset**: `python -m ml.dataset_quality clasificacion|segmentacion`.

Documentación: [`docs/`](docs/) — `arquitectura_logica.md`, `arquitectura_fisica.md`, `deep_learning.md`,
`dataset.md`, `modelos_ia.md`, `despliegue.md`.

### Modos de modelo

Prioridad al cargar (rutas calculadas desde `backend/`, no desde donde se lance Uvicorn):
1. **dual**: `plant_classifier.keras` + `disease_classifier.keras` (+ JSON de clases y `model_version.json`).
2. **legacy** (temporal): `CNN_MODEL_PATH` (`plant_disease_cnn.h5`) + `plant_disease_cnn_classes.json`
   (`{"clases":[{"planta":"...","nombre_cientifico":"...","enfermedad":"..."}], "preprocesado":"0-1"}`, una entrada por salida
   del modelo, en el mismo orden). Sin ese JSON el .h5 no se puede interpretar y no se usa.
3. **no_disponible**: se usa **Gemini Vision** como fallback (misma clave `AI_API_KEY` del `.env`; la imagen se envía
   como bytes/base64 desde el backend, resultado con `fuente_diagnostico: "gemini_vision"`). Si Gemini también falla,
   el usuario ve un error amigable; el detalle técnico va solo al log. Al existir `plant_classifier.keras` y
   `disease_classifier.keras` se usa el CNN automáticamente. Estado: `GET /api/diagnostico/estado`.

### Dataset y reentrenamiento

Las etiquetas viven en `backend/dataset/metadata.csv` (nunca se infieren del nombre del archivo):

```
imagen,planta,nombre_cientifico,enfermedad,estado
guacimo_001.jpg,Guácimo,Guazuma ulmifolia,Tuberculosis,Enferma
```

- **Nueva planta o enfermedad**: copia las fotos a `backend/dataset/images/`, añade sus filas al CSV
  (`estado` = `Sana` y enfermedad vacía/`Sana` para hojas sanas) y reentrena. Opcional: agrega el texto base de
  la enfermedad en `backend/app/services/models/disease_knowledge.json`.
- **Entrenar** (requiere Python ≤ 3.12 por TensorFlow), desde `backend/`:
  `python -m ml.train` (opciones: `--backbone mobilenetv2`, `--epochs`, `--omitir-faltantes`, ...).
- **Salida** en `backend/app/services/models/`: `plant_classifier.keras`, `disease_classifier.keras`,
  `plant_classes.json`, `disease_classes.json`, `model_version.json`, `metrics/` (accuracy, precision, recall, F1,
  matriz de confusión) y `versions/<versión>/` (copia versionada). El servidor recarga los modelos al cambiar.
- `python -m ml.import_plantvillage RUTA` importa datasets estilo PlantVillage al CSV.
- **Pruebas**: `python -m pytest tests` (usan imágenes sintéticas etiquetadas por CSV; validan el pipeline, no la
  precisión sobre plantas reales).

### Flora

El CNN identifica planta/enfermedad/confianza/gravedad. Flora (Gemini) solo explica, da prevención y recomendaciones
y responde preguntas con el último diagnóstico como contexto; tiene prohibido inventar o corregir la planta o enfermedad.

El avatar 3D de Flora se creó en VRoid Studio. Se sirve desde `frontend/assets/flora/Flora_FitoScan.vrm`
y usa Three.js/three-vrm fijados mediante CDN; requiere conexión a Internet para
esas dependencias. Si no están disponibles, el avatar 2D existente sigue activo.
El comportamiento idle, los gestos por contexto, la cámara, la voz y la carga
VRMA opcional están separados en módulos. El detalle de la integración y las
capacidades inspeccionadas del VRM están en
[`docs/flora-avatar-3d.md`](docs/flora-avatar-3d.md).
## Base de datos

Ver [database/schema.sql](database/schema.sql) para las tablas: `usuarios`, `plantas`, `diagnosticos`,
`historial`, `consultas_chatbot`, `recomendaciones`, `SEGUIMIENTOS`, `REGISTROS_SEGUIMIENTO` y
`TRATAMIENTOS`. La versión anterior de `SEGUIMIENTO_CULTIVO` se conserva para leer registros existentes.
