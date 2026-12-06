"""Seguimientos independientes, registros de evolución y tratamientos."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class SeguimientoCultivoLegacy(Base):
    """Tabla de seguimiento previa, mantenida para no perder los registros existentes."""

    __tablename__ = "SEGUIMIENTO_CULTIVO"

    id_seguimiento: Mapped[int] = mapped_column(primary_key=True, index=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    id_diagnostico: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id", ondelete="CASCADE"), nullable=False)
    diagnostico_actual_id: Mapped[int] = mapped_column(
        ForeignKey("diagnosticos.id", ondelete="CASCADE"), nullable=False
    )
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    estado_cultivo: Mapped[str] = mapped_column(String(30), nullable=False)
    gravedad_anterior: Mapped[str] = mapped_column(String(30), nullable=False)
    gravedad_actual: Mapped[str] = mapped_column(String(30), nullable=False)
    evolucion: Mapped[str] = mapped_column(String(30), nullable=False)
    enfermedad_actual: Mapped[str] = mapped_column(String(150), nullable=False)
    confianza_actual: Mapped[float] = mapped_column(Float, nullable=False)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    imagen_url: Mapped[str] = mapped_column(String(255), nullable=False)
    archivo_imagen: Mapped[str | None] = mapped_column(String(255), nullable=True)


class SeguimientoCultivo(Base):
    __tablename__ = "SEGUIMIENTOS"

    id_seguimiento: Mapped[int] = mapped_column(primary_key=True, index=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    planta: Mapped[str] = mapped_column(String(120), nullable=False)
    fecha_inicio: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    id_diagnostico_inicial: Mapped[int] = mapped_column(
        ForeignKey("diagnosticos.id", ondelete="CASCADE"), nullable=False
    )
    imagen_inicial: Mapped[str] = mapped_column(String(255), nullable=False)
    archivo_imagen_inicial: Mapped[str] = mapped_column(String(255), nullable=False)
    estado_inicial: Mapped[str] = mapped_column(String(40), nullable=False)
    diagnostico_inicial: Mapped[str] = mapped_column(String(150), nullable=False)
    gravedad_inicial: Mapped[str] = mapped_column(String(30), nullable=False)
    confianza_inicial: Mapped[float] = mapped_column(Float, nullable=False)
    explicacion_inicial: Mapped[str] = mapped_column(Text, nullable=False)
    recomendaciones_iniciales: Mapped[str] = mapped_column(Text, nullable=False)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    area_inicial: Mapped[float | None] = mapped_column(Float, nullable=True)  # % afectado en t0
    metodo_area_inicial: Mapped[str | None] = mapped_column(String(30), nullable=True)
    archivo_mascara_inicial: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Ficha inteligente (Módulo 4) - campos aditivos, compatibles con datos existentes
    nombre_ficha: Mapped[str | None] = mapped_column(String(150), nullable=True)
    variedad: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ubicacion: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitud: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitud: Mapped[float | None] = mapped_column(Float, nullable=True)
    fecha_siembra: Mapped[date | None] = mapped_column(Date, nullable=True)
    notas_cultivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    archivado_en: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    proxima_revision: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado_ficha: Mapped[str] = mapped_column(String(30), nullable=False, default="activo")


class RegistroSeguimiento(Base):
    __tablename__ = "REGISTROS_SEGUIMIENTO"

    id_registro: Mapped[int] = mapped_column(primary_key=True, index=True)
    id_seguimiento: Mapped[int] = mapped_column(
        ForeignKey("SEGUIMIENTOS.id_seguimiento", ondelete="CASCADE"), nullable=False, index=True
    )
    diagnostico_id: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id", ondelete="CASCADE"), nullable=False)
    foto_equivalente: Mapped[bool | None] = mapped_column(Boolean)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    imagen: Mapped[str] = mapped_column(String(255), nullable=False)
    archivo_imagen: Mapped[str] = mapped_column(String(255), nullable=False)
    estado_actual: Mapped[str] = mapped_column(String(40), nullable=False)
    diagnostico_actual: Mapped[str] = mapped_column(String(150), nullable=False)
    gravedad_actual: Mapped[str] = mapped_column(String(30), nullable=False)
    confianza_actual: Mapped[float] = mapped_column(Float, nullable=False)
    evolucion: Mapped[str] = mapped_column(String(30), nullable=False)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    explicacion: Mapped[str] = mapped_column(Text, nullable=False)
    recomendaciones: Mapped[str] = mapped_column(Text, nullable=False)
    area_afectada: Mapped[float | None] = mapped_column(Float, nullable=True)  # % afectado en este registro
    metodo_area: Mapped[str | None] = mapped_column(String(30), nullable=True)
    archivo_mascara: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Tratamiento(Base):
    __tablename__ = "TRATAMIENTOS"

    id_tratamiento: Mapped[int] = mapped_column(primary_key=True, index=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    id_diagnostico: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id", ondelete="CASCADE"), nullable=False)
    seguimiento_id: Mapped[int | None] = mapped_column(
        ForeignKey("SEGUIMIENTO_CULTIVO.id_seguimiento", ondelete="SET NULL"), nullable=True
    )
    id_seguimiento: Mapped[int | None] = mapped_column(
        ForeignKey("SEGUIMIENTOS.id_seguimiento", ondelete="CASCADE"), nullable=True, index=True
    )
    id_registro: Mapped[int | None] = mapped_column(
        ForeignKey("REGISTROS_SEGUIMIENTO.id_registro", ondelete="SET NULL"), nullable=True
    )
    tratamiento: Mapped[str] = mapped_column(Text, nullable=False)
    producto: Mapped[str] = mapped_column(String(150), nullable=False)
    dosis: Mapped[str] = mapped_column(String(100), nullable=False)
    costo: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    fecha_aplicacion: Mapped[date] = mapped_column(Date, nullable=False)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    resultado: Mapped[str | None] = mapped_column(Text, nullable=True)
    impacto: Mapped[str | None] = mapped_column(String(30), nullable=True)
