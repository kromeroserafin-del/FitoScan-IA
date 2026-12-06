# Fase 1 - Preparación y seguridad

## Archivos creados

- `backend/alembic.ini`
- `backend/migrations/env.py`
- `backend/migrations/versions/20261125_0001_baseline.py`
- `backend/tests/test_phase1_security.py`
- `docs/fase1.md`

## Archivos modificados

- `backend/app/core/config.py`
- `backend/app/main.py`
- `backend/app/api/routes/auth.py`
- `backend/app/schemas/auth.py`
- `backend/.env.example`
- `backend/requirements.txt`

## Funcionalidades implementadas

- Bloqueo de CORS comodín en producción.
- Lista de orígenes frontend separada por comas.
- Cabeceras HTTP defensivas.
- Validación de secretos críticos al iniciar producción.
- Validación de la configuración de recuperación de contraseña.
- Bloqueo temporal básico después de intentos fallidos de login.
- Creación automática de administrador limitada al entorno de desarrollo.
- Esquema Pydantic actualizado sin la configuración obsoleta de `UsuarioOut`.
- Alembic preparado para migraciones versionadas.
- Migración baseline sin eliminación de datos.

## Validación

- Suite completa: 58 pruebas aprobadas y 2 omitidas.
- Pruebas específicas de seguridad y autenticación: 11 aprobadas.
- Sintaxis de `backend/app/main.py`: sin errores Pylance.
- Migración Alembic probada contra SQLite temporal: revisión `fitoscan_0001 (head)`.

## Ejecución local

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider tests
.\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
```

No ejecutes `upgrade head` sobre una base real hasta confirmar la configuración de `DATABASE_URL` y disponer de una copia de respaldo.
