"""add status_updated_at to task

Revision ID: 8554b75532d1
Revises: 002
Create Date: 2026-05-21 14:42:46.328191

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from task_service.core.config import settings



# revision identifiers, used by Alembic.
revision: str = '002'
down_revision: Union[str, None] = '001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем поле status_updated_at с дефолтным значением
    op.add_column(
        'tasks',
        sa.Column(
            'status_updated_at',
            sa.DateTime(timezone=False),
            server_default=sa.text("TIMEZONE('UTC', CURRENT_TIMESTAMP)"),
            nullable=False
        ),
        schema=settings.POSTGRES_SCHEMA,
    )

    # Обновляем существующие записи с указанием схемы
    op.execute(
        f"UPDATE {settings.POSTGRES_SCHEMA}.tasks SET status_updated_at = created_at WHERE status_updated_at IS NULL"
    )

def downgrade() -> None:
    # Удаляем поле при откате миграции
    op.drop_column('tasks', 'status_updated_at', schema=settings.POSTGRES_SCHEMA)