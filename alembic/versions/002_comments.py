"""comments

Revision ID: bd08a1d1a2be
Revises: 001
Create Date: 2026-05-15 14:31:24.883831

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002'
down_revision: Union[str, None] = '001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not op.has_table('comments', schema='task_service'):
        op.create_table(
            'comments',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False, primary_key=True),
            sa.Column('user_name', sa.String(length=50), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column(
                'created_at',
                sa.DateTime(timezone=False),
                server_default=sa.text("timezone('UTC', CURRENT_TIMESTAMP)"),
                nullable=False
            ),
            sa.Column(
                'updated_at',
                sa.DateTime(timezone=False),
                server_default=sa.text("timezone('UTC', CURRENT_TIMESTAMP)"),
                onupdate=sa.text("timezone('UTC', CURRENT_TIMESTAMP)"),
                nullable=False
            ),
            # Добавляем колонку task_id для внешнего ключа
            sa.Column('task_id', sa.Integer(), nullable=False),
            schema='task_service'  # Указываем схему
        )

        # Теперь создаём внешний ключ — после того, как колонка task_id существует
        op.create_foreign_key(
            'fk_comments_task_id_tasks',
            'comments', 'tasks',
            ['task_id'], ['id'],
            ondelete='CASCADE',
            source_schema='task_service',  # Схема исходной таблицы
            referent_schema='task_service'   # Схема целевой таблицы
        )

def downgrade() -> None:
    if op.has_table('comments', schema='task_service'):
        # Удаляем внешний ключ перед удалением таблицы
        op.drop_constraint(
            'fk_comments_task_id_tasks',
            'comments',
            type_='foreignkey',
            schema='task_service'
        )
        # Удаляем таблицу comments из схемы task_service
        op.drop_table('comments', schema='task_service')