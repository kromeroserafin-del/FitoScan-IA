"""Esquemas para inteligencia climática (Open-Meteo)."""
from datetime import datetime

from pydantic import BaseModel, Field


class ClimaConsultaIn(BaseModel):
    latitud: float = Field(ge=-90, le=90)
    longitud: float = Field(ge=-180, le=180)
    cultivo: str | None = Field(default=None, max_length=120)
    ubicacion: str = Field(default="", max_length=255)
    consulta_origen_id: int | None = Field(default=None, gt=0)
    cultivo_id: int | None = Field(default=None, gt=0)
    dias_pronostico: int = Field(default=3, ge=1, le=7)


class ClimaActualOut(BaseModel):
    temperatura_c: float | None = None
    sensacion_termica_c: float | None = None
    humedad_relativa_pct: float | None = None
    precipitacion_mm: float | None = None
    viento_kmh: float | None = None
    codigo_tiempo: int | None = None
    tiempo_descripcion: str | None = None
    observado_en: str | None = None


class PronosticoDiaOut(BaseModel):
    fecha: str
    codigo_tiempo: int | None = None
    indice_uv_max: float | None = None
    radiacion_solar_mj_m2: float | None = None
    temperatura_max_c: float | None = None
    temperatura_min_c: float | None = None
    precipitacion_mm: float | None = None
    probabilidad_precipitacion_pct: float | None = None


class RiesgoClimaOut(BaseModel):
    nivel: str  # bajo | medio | alto
    tipo: str
    mensaje: str


class ClimaRespuestaOut(BaseModel):
    fuente: str = "open-meteo"
    consultado_en: datetime
    cache: bool = False
    latitud: float
    longitud: float
    cultivo: str | None = None
    altitud_m: float | None = None
    actual: ClimaActualOut
    pronostico: list[PronosticoDiaOut] = Field(default_factory=list)
    riesgos: list[RiesgoClimaOut] = Field(default_factory=list)
    recomendacion: str


class EvaluacionClimaticaOut(BaseModel):
    titulo: str
    detalle: str
    institucion: str | None = None
    fuente_url: str | None = None


class ConsultaClimaticaOut(BaseModel):
    id: int
    fecha: datetime
    ubicacion: str
    cultivo_id: int | None
    dias_pronostico: int
    resultado: ClimaRespuestaOut
    evaluacion: EvaluacionClimaticaOut
