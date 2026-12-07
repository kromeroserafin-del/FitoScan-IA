"""Esquemas Pydantic para el módulo de diagnóstico por imagen."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SegmentacionOut(BaseModel):
    metodo: str  # unet | heuristica_color
    area_afectada: float | None = None  # % del tejido vegetal visible
    version_modelo: str | None = None
    visual_base64: str | None = None  # PNG (imagen con la zona afectada resaltada)
    aproximada: bool = False  # True cuando no proviene de la U-Net entrenada


class DiagnosticoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    tiene_imagen: bool = False
    tiene_mascara_binaria: bool = False
    tiene_mascara: bool = False
    seguimiento_id: int | None = None
    seguimiento_archivado: bool = False
    referencia_seguimiento: str | None = None
    planta: str
    nombre_cientifico: str | None = None
    confianza_planta: float | None = None  # 0-1
    enfermedad: str
    confianza_enfermedad: float  # 0-1
    estado: str = ""  # Planta sana | Enfermedad detectada | Resultado no concluyente
    gravedad: str  # Ninguna | Baja | Media | Alta | No determinada
    explicacion: str
    recomendaciones: list[str]
    advertencias: list[str] = []
    fuente_planta: str | None = None  # modelo_local | externo:<proveedor> | ninguna | gemini_vision
    fuente_diagnostico: str | None = None  # cnn | gemini_vision
    version_modelo: str | None = None
    area_afectada: float | None = None
    segmentacion: SegmentacionOut | None = None
    motivo_segmentacion: str | None = None
    fecha: datetime | None = None


class EstadoModeloOut(BaseModel):
    disponible: bool
    modo: str = "no_disponible"  # dual | legacy | no_disponible
    modelo_planta: bool = False
    modelo_enfermedad: bool = False
    version: str | None = None
    entrenado_en: str | None = None
    backbone: str | None = None
    plantas: list[str]
    enfermedades: list[str]
    umbral_planta: float
    umbral_enfermedad: float
    fuente_activa: str = "ninguna"  # cnn | gemini_vision | ninguna
    gemini_vision: bool = False
    segmentacion: dict | None = None  # estado del modelo de segmentación (U-Net)

