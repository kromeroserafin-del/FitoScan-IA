# Despliegue

## Desarrollo (SQLite)

```
cd backend
python -m venv .venv
.venv\Scripts\activate           # Windows
pip install -r requirements.txt
copy .env.example .env           # y completar valores (ver abajo)
uvicorn app.main:app --reload --port 8000
```

Frontend (otra terminal, puerto por defecto): `cd frontend; python server.py --port 5500` → http://localhost:5500. El lanzador de Windows elige automáticamente un puerto libre entre 5500 y 5599 si el predeterminado está ocupado.

`.env` mínimo para desarrollo:

```
DATABASE_URL=sqlite:///./fitoscan.db
SECRET_KEY=<cadena aleatoria larga>
AI_API_URL=<endpoint compatible con OpenAI de Gemini>
AI_API_KEY=<clave de Gemini>        # solo en el backend, nunca en el frontend
# Origen por defecto; en desarrollo también se admite localhost en un puerto alternativo.
FRONTEND_ORIGIN=http://localhost:5500
```

Al arrancar, `Base.metadata.create_all` crea las tablas y `asegurar_columnas()` añade las columnas nuevas (área afectada, método y archivo de máscara, intención y confianza) en bases existentes sin perder datos.

> TensorFlow solo es necesario para los modelos Keras (CNN y U-Net). El clasificador de intenciones (scikit-learn/joblib) y todas las pruebas funcionan sin TensorFlow.

## Pruebas

```
cd backend
python -m pytest -q
```

## Producción (propuesta con PostgreSQL)

1. Crear la base: `createdb fitoscan_db` y ejecutar `database/schema.sql` (o dejar que SQLAlchemy cree las tablas).
2. `DATABASE_URL=postgresql+psycopg2://usuario:clave@host:5432/fitoscan_db` (`psycopg2-binary` ya está instalado).
3. Migrar los datos de SQLite si se necesitan (exportar/importar tabla por tabla).
4. Ejecutar Uvicorn sin `--reload` detrás de un proxy inverso con HTTPS: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2`.
5. Servir `frontend/` como estático y fijar `FRONTEND_ORIGIN` al dominio real (y restringir CORS).
6. Cambiar `SECRET_KEY`, `ADMIN_PASSWORD` y desactivar `PASSWORD_RESET_DEV_MODE`.
7. Copiar los artefactos de IA a `backend/app/services/models/` (`*.keras`, `*.joblib`, metadatos).

## Entrenamiento

Ver `dataset.md` y `modelos_ia.md`. Los modelos de planta/enfermedad y la U-Net están **pendientes de entrenamiento** hasta contar con los datasets descritos.
