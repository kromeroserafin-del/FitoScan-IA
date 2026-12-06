"""Configuración centralizada de la aplicación, cargada desde variables de entorno (.env)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, sin importar desde qué carpeta se ejecute uvicorn
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "FitoScan API"
    API_V1_PREFIX: str = "/api"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "postgresql://fitoscan_user:fitoscan_pass@localhost:5432/fitoscan_db"

    SECRET_KEY: str = "change-this-secret-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    AI_API_URL: str = ""
    AI_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o-mini"  # uno o varios modelos separados por comas (respaldo)
    AI_TIMEOUT_SECONDS: float = 60

    # Usuario administrador que se crea automáticamente si no existe
    ADMIN_NOMBRE: str = "admin"
    ADMIN_CORREO: str = "admin@fitoscan.com"
    ADMIN_PASSWORD: str = "admin123"

    # Correo de soporte (remitente por defecto de los correos del sistema)
    SUPPORT_EMAIL: str = "soporte@fitoscan.com"

    # Recuperación de contraseña: si SMTP_HOST está vacío no se envía correo real.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    RESET_CODE_MINUTES: int = 15
    # Solo desarrollo: devuelve el código en la respuesta cuando no hay SMTP. Poner False en producción.
    PASSWORD_RESET_DEV_MODE: bool = True

    # Modelos de visión (planta + enfermedad). Se entrenan con `python -m ml.train`.
    CNN_MODEL_PATH: str = "app/services/models/plant_disease_cnn.h5"  # modelo legacy (temporal)
    MODELS_DIR: str = "app/services/models"  # relativa a backend/ si no es absoluta
    CNN_IMAGE_SIZE: int = 224  # solo se usa si model_version.json no indica otro tamaño
    UMBRAL_PLANTA: float = 0.70
    UMBRAL_ENFERMEDAD: float = 0.70

    # Segmentación de la lesión (U-Net). Archivos en MODELS_DIR: disease_segmentation.keras + segmentation_metadata.json
    UMBRAL_MASCARA: float = 0.5  # probabilidad por píxel a partir de la cual se considera lesión
    SEGMENTACION_DEVOLVER_MASCARA: bool = True

    # Clasificador local de intenciones de Flora (TF-IDF + Regresión Logística, scikit-learn/joblib).
    UMBRAL_INTENCION: float = 0.50  # por debajo se considera intención incierta y se consulta a Gemini
    UMBRAL_FUERA_DOMINIO: float = 0.80  # confianza mínima para rechazar localmente sin llamar a Gemini

    # Seguimiento: variación mínima del área afectada (puntos porcentuales) para hablar de cambio real.
    SEGUIMIENTO_UMBRAL_CAMBIO_AREA: float = 5.0

    # Fallback visual externo OPCIONAL para especies que el modelo local no reconoce.
    # La clave vive solo aquí (backend/.env); nunca se envía al frontend.
    PLANT_FALLBACK_ENABLED: bool = False
    PLANT_FALLBACK_PROVIDER: str = "plantnet"  # plantnet | plantid
    PLANT_FALLBACK_URL: str = ""  # vacío = URL oficial del proveedor
    PLANT_FALLBACK_API_KEY: str = ""
    PLANT_FALLBACK_MIN_CONFIDENCE: float = 0.50
    PLANT_FALLBACK_TIMEOUT_SECONDS: float = 20

    # Gemini Vision (fallback cuando no hay CNN local). Por defecto reutiliza AI_API_KEY y AI_MODEL.
    GEMINI_VISION_ENABLED: bool = True
    GEMINI_API_KEY: str = ""  # vacío = usa AI_API_KEY
    GEMINI_VISION_MODEL: str = ""  # vacío = usa AI_MODEL (varios separados por comas)
    GEMINI_VISION_TIMEOUT_SECONDS: float = 60
    GEMINI_VISION_MAX_SIDE: int = 1600

    # Flora redacta la explicación/recomendaciones del diagnóstico ya decidido por el CNN.
    FLORA_EXPLICA_DIAGNOSTICO: bool = True
    FLORA_EXPLICA_TIMEOUT_SECONDS: float = 25

    # Orígenes separados por coma. Nunca se acepta "*" en producción.
    FRONTEND_ORIGIN: str = "http://localhost:5500"

    @property
    def frontend_origins(self) -> list[str]:
        configurados = []
        for origin in self.FRONTEND_ORIGIN.split(","):
            limpio = origin.strip().rstrip("/")
            if limpio:
                configurados.append(limpio)
        if self.ENVIRONMENT.lower() != "production":
            for origin in ("http://localhost:5500", "http://127.0.0.1:5500"):
                if origin not in configurados:
                    configurados.append(origin)
        return configurados


settings = Settings()

