"""posizione e luce della pianta

Revision ID: c3d5e7f9a1b2
Revises: f092771fc978
Create Date: 2026-12-09 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d5e7f9a1b2'
down_revision: Union[str, Sequence[str], None] = 'f092771fc978'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Distanza dalla finestra e schermatura per ogni pianta, più l'ultima misura della luce."""
    with op.batch_alter_table("piante") as tabella:
        tabella.add_column(sa.Column("distanza_finestra", sa.String(length=10), nullable=True))
        tabella.add_column(sa.Column("schermatura", sa.String(length=10), nullable=False, server_default="nessuna"))
        tabella.add_column(sa.Column("lux_misurati", sa.Integer(), nullable=True))
        tabella.add_column(sa.Column("luce_misurata_il", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("piante") as tabella:
        tabella.drop_column("luce_misurata_il")
        tabella.drop_column("lux_misurati")
        tabella.drop_column("schermatura")
        tabella.drop_column("distanza_finestra")
