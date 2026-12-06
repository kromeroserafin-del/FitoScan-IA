"""Conserva por separado la máscara binaria y la superposición."""
from alembic import op
import sqlalchemy as sa

revision = "fitoscan_0003"
down_revision = "fitoscan_0002"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "archivo_mascara_binaria" not in {c["name"] for c in sa.inspect(bind).get_columns("diagnosticos")}:
        op.add_column("diagnosticos", sa.Column("archivo_mascara_binaria", sa.String(255)))
    if "foto_equivalente" not in {c["name"] for c in sa.inspect(bind).get_columns("REGISTROS_SEGUIMIENTO")}:
        op.add_column("REGISTROS_SEGUIMIENTO", sa.Column("foto_equivalente", sa.Boolean()))


def downgrade():
    raise RuntimeError("La máscara original es un dato persistente.")
