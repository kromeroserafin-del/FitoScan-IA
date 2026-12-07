"""Registra el estado de los análisis iniciados por la interfaz."""
from alembic import op
import sqlalchemy as sa

revision = "fitoscan_0004"
down_revision = "fitoscan_0003"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("trabajos_diagnostico"):
        return
    op.create_table(
        "trabajos_diagnostico",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("vence_en", sa.Float, nullable=False),
        sa.Column("diagnostico_id", sa.Integer, sa.ForeignKey("diagnosticos.id", ondelete="SET NULL")),
        sa.Column("error", sa.String(300)),
        sa.Column("motivo_segmentacion", sa.String(50)),
    )
    op.create_index("ix_trabajos_diagnostico_usuario_id", "trabajos_diagnostico", ["usuario_id"])
    op.create_index("ix_trabajos_diagnostico_vence_en", "trabajos_diagnostico", ["vence_en"])


def downgrade():
    if sa.inspect(op.get_bind()).has_table("trabajos_diagnostico"):
        op.drop_table("trabajos_diagnostico")
