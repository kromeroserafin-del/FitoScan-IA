"""Importa todos los modelos para que SQLAlchemy los registre en Base.metadata."""
from app.models.user import Usuario
from app.models.plant import Planta
from app.models.diagnosis import Diagnostico, Historial, Recomendacion
from app.models.chat import ConsultaChatbot
from app.models.alert import Alerta

__all__ = ["Usuario", "Planta", "Diagnostico", "Historial", "Recomendacion", "ConsultaChatbot", "Alerta"]
