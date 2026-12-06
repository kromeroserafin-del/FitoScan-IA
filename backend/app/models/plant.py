"""Modelo ORM de plantas registradas en el sistema."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Planta(Base):
    __tablename__ = "plantas"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    nombre_comun: Mapped[str] = mapped_column(String(120), nullable=False)
    nombre_cientifico: Mapped[str] = mapped_column(String(150), nullable=True)
    familia: Mapped[str] = mapped_column(String(120), nullable=True)

    diagnosticos = relationship("Diagnostico", back_populates="planta")
