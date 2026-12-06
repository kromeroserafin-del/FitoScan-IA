"""Instantáneas de consultas climáticas solicitadas por el usuario."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class ConsultaClimatica(Base):
    __tablename__ = "consultas_climaticas"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    cultivo_id: Mapped[int | None] = mapped_column(ForeignKey("SEGUIMIENTOS.id_seguimiento"), index=True)
    ubicacion: Mapped[str] = mapped_column(String(255))
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resultado: Mapped[dict] = mapped_column(JSON)
