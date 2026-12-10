"""add user_id to applications

Revision ID: 0068a2042a9a
Revises: 9e57f18b8d81
Create Date: 2026-11-25 20:38:38.683679

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0068a2042a9a'
down_revision: Union[str, Sequence[str], None] = '9e57f18b8d81'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("applications", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id") ,nullable=True))

def downgrade() -> None:
    op.drop_column("applications", "user_id")
