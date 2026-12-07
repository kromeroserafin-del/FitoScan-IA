"""Modelos ORM de diagnósticos, historial y recomendaciones asociadas."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class TrabajoDiagnostico(Base):
    __tablename__ = "trabajos_diagnostico"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    estado: Mapped[str] = mapped_column(String(20))
    vence_en: Mapped[float] = mapped_column(Float, index=True)
    diagnostico_id: Mapped[int | None] = mapped_column(ForeignKey("diagnosticos.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(String(300))
    motivo_segmentacion: Mapped[str | None] = mapped_column(String(50))


def calcular_estado(enfermedad: str) -> str:
    """Solo para registros antiguos sin `estado` guardado."""
    texto = enfermedad.lower()
    if "no determinada" in texto:
        return "Resultado no concluyente"
    return "Planta sana" if "saludable" in texto or "sana" in texto else "Enfermedad detectada"


class Diagnostico(Base):
    __tablename__ = "diagnosticos"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    planta_id: Mapped[int] = mapped_column(ForeignKey("plantas.id"), nullable=True)

    enfermedad: Mapped[str] = mapped_column(String(150), nullable=False)
    confianza: Mapped[float] = mapped_column(Float, nullable=False)  # legado: % de confianza de la enfermedad (0-100)
    confianza_planta: Mapped[float] = mapped_column(Float, nullable=True)  # 0-1
    confianza_enfermedad: Mapped[float] = mapped_column(Float, nullable=True)  # 0-1
    nombre_cientifico: Mapped[str] = mapped_column(String(150), nullable=True)
    fuente_planta: Mapped[str] = mapped_column(String(40), nullable=True)  # modelo_local | externo:<proveedor> | ninguna | gemini_vision
    fuente_diagnostico: Mapped[str] = mapped_column(String(30), nullable=True)  # cnn | gemini_vision
    version_modelo: Mapped[str] = mapped_column(String(60), nullable=True)
    area_afectada: Mapped[float] = mapped_column(Float, nullable=True)  # % del tejido vegetal visible
    metodo_segmentacion: Mapped[str] = mapped_column(String(30), nullable=True)  # unet | heuristica_color
    version_segmentacion: Mapped[str] = mapped_column(String(60), nullable=True)
    gravedad: Mapped[str] = mapped_column(String(20), nullable=False)  # Ninguna | Baja | Media | Alta | No determinada
    estado: Mapped[str] = mapped_column(String(30), nullable=True)  # Planta sana | Enfermedad detectada | Resultado no concluyente
    explicacion: Mapped[str] = mapped_column(Text, nullable=True)
    imagen_url: Mapped[str] = mapped_column(String(255), nullable=True)
    archivo_imagen: Mapped[str | None] = mapped_column(String(255))
    archivo_mascara_binaria: Mapped[str | None] = mapped_column(String(255))
    archivo_mascara: Mapped[str | None] = mapped_column(String(255))
    advertencias: Mapped[list | None] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    usuario = relationship("Usuario", back_populates="diagnosticos")
    planta = relationship("Planta", back_populates="diagnosticos")
    recomendaciones = relationship("Recomendacion", back_populates="diagnostico", order_by="Recomendacion.id")
    historial = relationship("Historial", back_populates="diagnostico")


class Historial(Base):
    __tablename__ = "historial"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    diagnostico_id: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id"), nullable=False)
    registrado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    diagnostico = relationship("Diagnostico", back_populates="historial")


class Recomendacion(Base):
    __tablename__ = "recomendaciones"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    diagnostico_id: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id"), nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)

    diagnostico = relationship("Diagnostico", back_populates="recomendaciones")
