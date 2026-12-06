# Arquitectura física

```mermaid
flowchart LR
    C["Cliente<br/>PC / tablet / celular<br/>(navegador)"]
    F["Frontend estático<br/>puertos 5500-5599<br/>(servidor local IPv4 + IPv6)"]
    B["Backend FastAPI<br/>Uvicorn · puerto 8000"]
    L["IA local (mismo proceso)<br/>CNN .keras · U-Net .keras<br/>TF-IDF + LR .joblib"]
    S[("SQLite<br/>actual (desarrollo)")]
    P[("PostgreSQL<br/>propuesto (producción)")]
    G["Gemini (externo, HTTPS)"]
    C -->|HTTP| F
    C -->|"REST + JWT"| B
    B --> L
    B --> S
    B -.->|"migración"| P
    B -->|"API key solo en backend"| G
```

| Nodo | Detalle |
|---|---|
| Cliente | Cualquier navegador moderno en PC, tablet o celular. Nunca ve la API key de Gemini. |
| Frontend | Archivos estáticos en loopback IPv4 e IPv6; usa **5500** o el primer puerto libre hasta **5599**. En desarrollo CORS admite orígenes localhost; en producción se configura el origen exacto. |
| Backend | FastAPI sobre Uvicorn en el puerto **8000** (`/api/...`). Carga perezosa de los modelos. |
| Base de datos | **SQLite** en desarrollo (`DATABASE_URL=sqlite:///...`). **PostgreSQL** propuesto en producción: basta cambiar `DATABASE_URL`; el esquema (`database/schema.sql`) ya está escrito en SQL compatible con PostgreSQL y los modelos usan SQLAlchemy sin sintaxis específica de SQLite. `psycopg2-binary` ya está en `requirements.txt`. |
| IA local | Modelos Keras y el pipeline scikit-learn se cargan desde `app/services/models/`. Sin GPU se ejecuta en CPU; si falta un modelo el sistema lo informa y usa el respaldo documentado. |
| IA externa | Gemini (Flora y, opcionalmente, visión). Solo se invoca desde el backend. |

## Puertos y variables

| Elemento | Valor por defecto |
|---|---|
| Frontend | 5500 por defecto; 5500-5599 si está ocupado |
| Backend | 8000 |
| Secretos | `backend/.env` (no se versiona) |
