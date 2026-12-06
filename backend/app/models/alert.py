"""Alertas automáticas generadas por reglas de diagnóstico, seguimiento y clima."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Alerta(Base):
    __tablename__ = "ALERTAS"

    id_alerta: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)  # diagnostico|seguimiento|clima|sistema
    severidad: Mapped[str] = mapped_column(String(20), nullable=False, default="media")  # baja|media|alta
    titulo: Mapped[str] = mapped_column(String(180), nullable=False)
    mensaje: Mapped[str] = mapped_column(Text, nullable=False)
    origen: Mapped[str] = mapped_column(String(60), nullable=False, default="sistema")
    referencia_tipo: Mapped[str | None] = mapped_column(String(40), nullable=True)
    referencia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    leida: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    activa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    creada_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
