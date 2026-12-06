"""FitoScan baseline migration marker.

Revision ID: fitoscan_0001
Revises: None
Create Date: 2026-11-25
"""
from alembic import op

revision = "fitoscan_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Baseline for databases that already contain FitoScan tables."""
    bind = op.get_bind()

    # SQLAlchemy creates missing tables, but does not delete or overwrite existing data.
    from app.db.database import Base
    import app.models.chat  # noqa: F401
    import app.models.diagnosis  # noqa: F401
    import app.models.password_reset  # noqa: F401
    import app.models.plant  # noqa: F401
    import app.models.seguimiento  # noqa: F401
    import app.models.user  # noqa: F401

    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    """The baseline intentionally cannot remove existing application data."""
    pass
