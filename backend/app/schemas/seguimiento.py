"""Esquemas API para seguimientos independientes y sus registros sucesivos."""
from datetime import date, datetime

from app.schemas.climate import ConsultaClimaticaOut
from pydantic import BaseModel, ConfigDict, Field


class TratamientoCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    tratamiento: str = Field(min_length=1, max_length=2000)
    producto: str = Field(min_length=1, max_length=150)
    dosis: str = Field(min_length=1, max_length=100)
    fecha: date
    costo: float = Field(default=0, ge=0, allow_inf_nan=False)
    observaciones: str | None = Field(default=None, max_length=4000)


class TratamientoOut(BaseModel):
    id_tratamiento: int
    fecha: date
    tratamiento: str
    producto: str
    dosis: str
    costo: float
    observaciones: str | None
    resultado: str | None
    impacto: str | None


class SeguimientoUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    nombre_ficha: str | None = Field(default=None, max_length=150)
    variedad: str | None = Field(default=None, max_length=120)
    ubicacion: str | None = Field(default=None, max_length=255)
    latitud: float | None = Field(default=None, ge=-90, le=90)
    longitud: float | None = Field(default=None, ge=-180, le=180)
    proxima_revision: date | None = None
    fecha_siembra: date | None = None
    notas_cultivo: str | None = Field(default=None, max_length=4000)
    estado_ficha: str | None = Field(default=None, max_length=30)
    observaciones: str | None = Field(default=None, max_length=4000)


class RegistroSeguimientoOut(BaseModel):
    id_registro: int
    fecha: datetime
    imagen: str
    estado_actual: str
    diagnostico_actual: str
    gravedad_actual: str
    confianza_actual: float
    evolucion: str
    observaciones: str | None
    explicacion: str
    recomendaciones: list[str]
    area_afectada: float | None = None  # % del tejido vegetal visible
    metodo_area: str | None = None  # unet | heuristica_color
    mascara: str | None = None  # URL de la imagen con la zona afectada resaltada
    variacion_area: float | None = None  # puntos porcentuales respecto al registro anterior (si es comparable)


class SeguimientoOut(BaseModel):
    id_seguimiento: int
    id_diagnostico_inicial: int | None = None
    nombre_cientifico: str | None = None
    consulta_climatica: ConsultaClimaticaOut | None = None
    planta: str
    fecha_inicio: datetime
    imagen_inicial: str
    estado_inicial: str
    diagnostico_inicial: str
    gravedad_inicial: str
    confianza_inicial: float
    explicacion_inicial: str
    recomendaciones_iniciales: list[str]
    observaciones: str | None
    estado_actual: str
    diagnostico_actual: str
    gravedad_actual: str
    confianza_actual: float
    evolucion: str
    explicacion_actual: str
    recomendaciones_actuales: list[str]
    area_inicial: float | None = None
    metodo_area_inicial: str | None = None
    mascara_inicial: str | None = None
    area_actual: float | None = None
    metodo_area_actual: str | None = None
    variacion_area_total: float | None = None  # t0 -> actual, en puntos porcentuales
    evolucion_total: str | None = None  # comparación t0 vs última observación
    registros: list[RegistroSeguimientoOut]
    tratamientos: list[TratamientoOut]
    # Ficha inteligente
    nombre_ficha: str | None = None
    variedad: str | None = None
    ubicacion: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    proxima_revision: date | None = None
    fecha_siembra: date | None = None
    notas_cultivo: str | None = None
    estado_ficha: str = "activo"

