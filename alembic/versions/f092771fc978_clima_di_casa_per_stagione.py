"""clima di casa per stagione

Revision ID: f092771fc978
Revises: 120a5a119fc6
Create Date: 2026-12-09 13:31:06.621067

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f092771fc978'
down_revision: Union[str, Sequence[str], None] = '120a5a119fc6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Valori iniziali per le case già esistenti: clima tipico di una casa italiana
CLIMA = {
    "inverno": (20.0, 40),
    "primavera": (21.0, 50),
    "estate": (26.0, 55),
    "autunno": (20.0, 50),
}


def upgrade() -> None:
    """Il periodo di riscaldamento lascia il posto a temperatura e umidità per stagione."""
    with op.batch_alter_table("casa") as tabella:
        for stagione, (temperatura, umidita) in CLIMA.items():
            tabella.add_column(sa.Column(f"temperatura_{stagione}", sa.Float(), nullable=False,
                                         server_default=str(temperatura)))
            tabella.add_column(sa.Column(f"umidita_{stagione}", sa.Integer(), nullable=False,
                                         server_default=str(umidita)))
        tabella.drop_column("riscaldamento_inizio")
        tabella.drop_column("riscaldamento_fine")


def downgrade() -> None:
    with op.batch_alter_table("casa") as tabella:
        tabella.add_column(sa.Column("riscaldamento_inizio", sa.String(length=5), nullable=False, server_default="10-15"))
        tabella.add_column(sa.Column("riscaldamento_fine", sa.String(length=5), nullable=False, server_default="04-15"))
        for stagione in CLIMA:
            tabella.drop_column(f"temperatura_{stagione}")
            tabella.drop_column(f"umidita_{stagione}")
