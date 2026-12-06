"""Esquemas de alertas automáticas."""
from datetime import datetime

from pydantic import BaseModel


class AlertaOut(BaseModel):
    id_alerta: int
    tipo: str
    severidad: str
    titulo: str
    mensaje: str
    origen: str
    referencia_tipo: str | None = None
    referencia_id: int | None = None
    leida: bool
    activa: bool
    creada_en: datetime


class AlertasResumenOut(BaseModel):
    total: int
    no_leidas: int
    alertas: list[AlertaOut]
