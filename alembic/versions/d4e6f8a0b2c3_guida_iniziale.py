"""guida iniziale

Revision ID: d4e6f8a0b2c3
Revises: c3d5e7f9a1b2
Create Date: 2026-12-09 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e6f8a0b2c3'
down_revision: Union[str, Sequence[str], None] = 'c3d5e7f9a1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Segna se la guida iniziale è stata vista. Chi ha già impostato la città o aggiunto
    delle piante ha già configurato l'app: per lui la guida non parte da sola."""
    with op.batch_alter_table("casa") as tabella:
        tabella.add_column(sa.Column("guida_completata", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(
        "UPDATE casa SET guida_completata = TRUE "
        "WHERE latitudine IS NOT NULL OR EXISTS (SELECT 1 FROM piante)"
    )


def downgrade() -> None:
    with op.batch_alter_table("casa") as tabella:
        tabella.drop_column("guida_completata")
