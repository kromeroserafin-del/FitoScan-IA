"""Esquemas Pydantic para el chatbot agrícola inteligente."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, PositiveInt


class MensajeChatRequest(BaseModel):
    mensaje: str = Field(max_length=8000)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=80)
    nueva_conversacion_id: UUID | None = None
    diagnostico_id: PositiveInt | None = None
    cultivo_id: PositiveInt | None = None


class MensajeChatResponse(BaseModel):
    respuesta: str
    conversation_id: str
    error: bool = False  # True cuando `respuesta` es un aviso (IA sin configurar, sin internet, etc.)
    intencion: str | None = None  # intención detectada por el clasificador local (TF-IDF + Regresión Logística)
    confianza_intencion: float | None = None  # 0-1
    origen: str = "gemini"  # gemini | local (rechazo fuera de dominio resuelto sin IA externa)


class EstadoChatbotResponse(BaseModel):
    servidor: bool
    ia_configurada: bool
    proveedor: str
    modelo: str
    clasificador_intenciones: bool = False
    version_clasificador: str | None = None

class TurnoChatOut(BaseModel):
    mensaje: str
    respuesta: str
    fecha: datetime


class ConversacionOut(BaseModel):
    id: str
    usuario_id: int
    titulo: str
    creado_en: datetime
    actualizado_en: datetime
    diagnostico_id: int | None
    cultivo_id: int | None
    contexto: dict | None
    mensajes: list[TurnoChatOut]
