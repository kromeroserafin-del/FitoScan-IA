"""Modelo ORM de consultas realizadas al chatbot agrícola (memoria de conversación)."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class ConsultaChatbot(Base):
    __tablename__ = "consultas_chatbot"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    mensaje_usuario: Mapped[str] = mapped_column(Text, nullable=False)
    respuesta_ia: Mapped[str] = mapped_column(Text, nullable=False)
    intencion: Mapped[str | None] = mapped_column(String(30), nullable=True)
    confianza_intencion: Mapped[float | None] = mapped_column(Float, nullable=True)
    diagnostico_id: Mapped[int | None] = mapped_column(ForeignKey("diagnosticos.id"))
    cultivo_id: Mapped[int | None] = mapped_column(ForeignKey("SEGUIMIENTOS.id_seguimiento"))
    contexto: Mapped[dict | None] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    usuario = relationship("Usuario", back_populates="consultas_chatbot")
