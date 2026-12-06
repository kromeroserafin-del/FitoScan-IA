# Arquitectura lógica (4 capas)

FitoScan se organiza en cuatro capas. Cada capa solo depende de la inmediatamente inferior.

```mermaid
flowchart TB
    subgraph P["1. Presentación (frontend/)"]
        UI["HTML + CSS + JS vanilla<br/>Panel · Diagnóstico · Chatbot (avatar.js) · Seguimiento · Historial"]
    end
    subgraph A["2. Aplicación / API (backend/app/api, schemas, core)"]
        R["FastAPI: auth · diagnostico · chatbot · seguimiento · historial · panel<br/>JWT · validación de imágenes · CORS · esquemas Pydantic"]
    end
    subgraph I["3. Inteligencia (backend/app/services, backend/ml)"]
        CNN["CNN planta + enfermedad (Keras)"]
        SEG["Segmentación U-Net (Keras)<br/>+ % área afectada"]
        INT["Intenciones: TF-IDF + LogisticRegression"]
        FLO["Flora → Gemini (externo)"]
        FUP["Evolución t0 vs t1 vs t2"]
    end
    subgraph D["4. Datos e infraestructura"]
        DB[("SQLite (dev) → PostgreSQL (producción)")]
        FS["Imágenes y máscaras (uploads/)"]
        MD["Modelos: .keras · .joblib · metadatos · métricas"]
        ENV[".env (JWT, API key de Gemini)"]
    end
    UI --> R --> CNN & SEG & INT & FLO & FUP
    CNN & SEG & INT & FLO & FUP --> DB & FS & MD
    R --> ENV
```

| Capa | Responsabilidad | Código |
|---|---|---|
| Presentación | Pantallas, subida de imágenes, visualización de la máscara y del % afectado, chat con avatar. Solo habla con la API REST. Menú: Panel principal, Diagnóstico, Chatbot agrícola, Seguimiento de cultivo, Historial de actividad. | `frontend/` |
| Aplicación/API | Autenticación JWT, hash de contraseñas, validación de tipo/tamaño/contenido de la imagen, orquestación, CORS, persistencia vía SQLAlchemy. | `backend/app/api`, `schemas`, `core`, `models` |
| Inteligencia | Inferencia local (CNN, U-Net, TF-IDF+LR), reglas de decisión por umbral de confianza, comparación temporal, Flora/Gemini. | `backend/app/services`, `backend/ml` |
| Datos e infraestructura | Base de datos relacional, archivos de imagen, artefactos de modelos, configuración y secretos. | `backend/app/db`, `database/schema.sql`, `app/services/models`, `.env` |

## Flujos por requerimiento

**RF-01 Diagnóstico por imagen**: imagen → validación → CNN (planta y enfermedad) → umbrales de confianza → segmentación → % de área → gravedad → explicación → historial. Si la confianza es baja el resultado es "No concluyente"; nunca se inventa un diagnóstico.

**RF-02 Flora**: usuario → FastAPI → TF-IDF → Regresión Logística → intención + confianza → contexto agrícola (último diagnóstico) → Gemini → respuesta. Gemini se conserva; `FUERA_DE_DOMINIO` con confianza ≥ 0,80 se rechaza localmente sin gastar la API externa; una intención agrícola con confianza ≥ 0,50 evita el filtro de tema de Gemini y se pasa como pista.

**RF-03 Seguimiento**: t0 → diagnóstico → segmentación → % afectado; t1 → ídem; se compara t0 vs t1 vs t2… y se etiqueta como *Mejorando*, *Sin cambios significativos*, *Empeorando*, *Saludable* o *No concluyente*. Las áreas solo se comparan si fueron medidas con el mismo método (U-Net o heurística) y el cambio debe superar 5 puntos porcentuales (`SEGUIMIENTO_UMBRAL_CAMBIO_AREA`).
