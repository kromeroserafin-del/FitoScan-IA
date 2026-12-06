"""Punto de entrada de la API FitoScan (FastAPI)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, alertas, auth, chatbot, clima, diagnostico, historial, panel, seguimiento, users
import logging

from app.core.config import settings
from app.core.security import hash_password
from app.db.database import Base, SessionLocal, asegurar_columnas, engine
from app.models.password_reset import CodigoRecuperacion  # noqa: F401  (registra la tabla)
from app.models.alert import Alerta  # noqa: F401  (registra la tabla)
from app.models.user import Usuario
from app.services import segmentation_service
from app.services.ai_service import detectar_proveedor, esta_configurado
from app.services.cnn_service import cnn_service
from app.services.legacy_crops import integrar_cultivos_anteriores

logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("fitoscan")

if settings.ENVIRONMENT.lower() == "production":
    if settings.SECRET_KEY in {"", "change-this-secret-key-in-production"}:
        raise RuntimeError("SECRET_KEY debe configurarse antes de iniciar FitoScan en producción")
    if settings.ADMIN_PASSWORD in {"", "admin123"}:
        raise RuntimeError("ADMIN_PASSWORD debe cambiarse antes de iniciar FitoScan en producción")
    if settings.PASSWORD_RESET_DEV_MODE:
        raise RuntimeError("PASSWORD_RESET_DEV_MODE debe ser false en producción")

# Crea las tablas si no existen (en producción usar Alembic para migraciones versionadas).
Base.metadata.create_all(bind=engine)
asegurar_columnas()
with SessionLocal.begin() as db:
    integrar_cultivos_anteriores(db)


def _crear_admin_por_defecto() -> None:
    """Crea el usuario administrador inicial solo con credenciales explícitas fuera de desarrollo."""
    if settings.ENVIRONMENT.lower() == "production":
        with SessionLocal() as db:
            if db.query(Usuario).filter(Usuario.rol == "administrador").first():
                return
        raise RuntimeError("No existe ningún administrador: cree uno explícitamente antes de habilitar producción")

    with SessionLocal() as db:
        if db.query(Usuario).filter(Usuario.rol == "administrador").first():
            return
        db.add(Usuario(
            nombre=settings.ADMIN_NOMBRE,
            correo=settings.ADMIN_CORREO,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            rol="administrador",
        ))
        db.commit()
        logger.info("Usuario administrador creado: %s", settings.ADMIN_CORREO)


_crear_admin_por_defecto()

if esta_configurado():
    logger.info("Chatbot listo: %s, modelo(s) %s", detectar_proveedor(), settings.AI_MODEL)
else:
    logger.warning("Chatbot SIN configurar: completa AI_API_KEY en backend/.env y reinicia el servidor")

cnn_service.precargar()
estado_segmentacion = segmentation_service.estado()
if estado_segmentacion["modelo_disponible"]:
    logger.info("U-Net cargada: %s", estado_segmentacion["version_modelo"])

app = FastAPI(title=settings.PROJECT_NAME, version="2.0.0")

if "*" in settings.frontend_origins:
    if settings.ENVIRONMENT.lower() == "production":
        raise RuntimeError("FRONTEND_ORIGIN no puede contener '*' en producción")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_origin_regex=(
        r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$"
        if settings.ENVIRONMENT.lower() != "production"
        else None
    ),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def agregar_cabeceras_seguras(request, call_next):
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.ENVIRONMENT.lower() == "production":
        respuesta.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return respuesta

app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(users.router, prefix=settings.API_V1_PREFIX)
app.include_router(diagnostico.router, prefix=settings.API_V1_PREFIX)
app.include_router(chatbot.router, prefix=settings.API_V1_PREFIX)
app.include_router(historial.router, prefix=settings.API_V1_PREFIX)
app.include_router(admin.router, prefix=settings.API_V1_PREFIX)
app.include_router(panel.router, prefix=settings.API_V1_PREFIX)
app.include_router(seguimiento.router, prefix=settings.API_V1_PREFIX)
app.include_router(clima.router, prefix=settings.API_V1_PREFIX)
app.include_router(alertas.router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["Estado"])
def estado():
    return {"status": "ok", "servicio": settings.PROJECT_NAME}
