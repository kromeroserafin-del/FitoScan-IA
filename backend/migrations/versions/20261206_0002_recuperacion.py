"""Datos persistentes para reabrir actividades y archivar cultivos."""
from alembic import op
import sqlalchemy as sa

from app.db.database import _COLUMNAS_NUEVAS
from app.models.climate import ConsultaClimatica
from app.services.legacy_crops import integrar_cultivos_anteriores
from sqlalchemy.orm import Session

revision = "fitoscan_0002"
down_revision = "fitoscan_0001"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for tabla, campos in _COLUMNAS_NUEVAS.items():
        if not inspector.has_table(tabla):
            continue
        existentes = {col["name"] for col in inspector.get_columns(tabla)}
        nombre_tabla = bind.dialect.identifier_preparer.quote(tabla)
        for campo in campos:
            if campo not in existentes:
                op.execute(sa.text(f"ALTER TABLE {nombre_tabla} ADD COLUMN {campo} {_COLUMNAS_NUEVAS[tabla][campo]}"))
    ConsultaClimatica.__table__.create(bind, checkfirst=True)
    with Session(bind) as db:
        integrar_cultivos_anteriores(db)
        db.flush()
        db.commit()


def downgrade():
    raise RuntimeError("Esta migración conserva los datos recuperables y no admite reversión destructiva.")
