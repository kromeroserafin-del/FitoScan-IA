"""Esquemas del historial de actividad y estadísticas del panel."""
from datetime import date, datetime

from pydantic import BaseModel, Field


class ActividadOut(BaseModel):
    tipo: str  # diagnostico | consulta | seguimiento | tratamiento
    id: int
    fecha: datetime
    referencia: str | None = None
    titulo: str | None = None
    resumen: str | None = None
    # Diagnóstico
    planta: str | None = None
    enfermedad: str | None = None
    nombre_cientifico: str | None = None
    confianza_planta: float | None = None  # 0-1
    confianza_enfermedad: float | None = None  # 0-1
    gravedad: str | None = None
    estado: str | None = None
    explicacion: str | None = None
    recomendaciones: list[str] = Field(default_factory=list)
    # Consulta a Flora
    mensaje: str | None = None
    respuesta: str | None = None
    # Seguimiento y tratamiento
    id_diagnostico: int | None = None
    id_seguimiento: int | None = None
    enfermedad_anterior: str | None = None
    enfermedad_actual: str | None = None
    estado_actual: str | None = None
    confianza_actual: float | None = None
    imagen_url: str | None = None
    gravedad_anterior: str | None = None
    gravedad_actual: str | None = None
    evolucion: str | None = None
    observaciones: str | None = None
    producto: str | None = None
    dosis: str | None = None
    costo: float | None = None
    fecha_aplicacion: date | None = None
    resultado: str | None = None
    impacto: str | None = None


class EstadisticasOut(BaseModel):
    diagnosticos_realizados: int
    plantas_registradas: int
    diagnosticos_saludables: int
    alertas_enfermedad: int
    consultas_flora: int
    seguimientos_realizados: int
    cultivos_registrados: int = 0
    cultivos_en_mejora: int
    plantas_en_observacion: int
