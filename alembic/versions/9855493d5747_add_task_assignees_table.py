"""Add task_assignees table

Revision ID: 9855493d5747
Revises: 54eebb85b403
Create Date: 2026-05-28 10:43:22.442243

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9855493d5747'
down_revision: Union[str, None] = '54eebb85b403'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    # Шаг 1. Удаляем некорректный внешний ключ (если он был создан)
    op.drop_constraint(
        'task_assignees_task_id_fkey',  # имя ограничения — может отличаться
        'task_assignees',
        schema='task_service'
    )

    # Шаг 2. Создаём правильный внешний ключ с указанием схем
    op.create_foreign_key(
        'fk_task_assignees_task_id',
        'task_assignees', 'tasks',
        ['task_id'], ['id'],
        source_schema='task_service',
        referent_schema='task_service',
        ondelete='CASCADE'
    )

    # Шаг 3. Исправляем DEFAULT для поля assigned_at
    # Сначала удаляем старый DEFAULT
    op.alter_column(
        'task_assignees',
        'assigned_at',
        schema='task_service',
        server_default=None
    )
    # Затем устанавливаем новый DEFAULT
    op.alter_column(
        'task_assignees',
        'assigned_at',
        schema='task_service',
        server_default=sa.text('CURRENT_TIMESTAMP')
    )


def downgrade():
    # Откат: возвращаем старый внешний ключ и DEFAULT
    op.drop_constraint(
        'fk_task_assignees_task_id',
        'task_assignees',
        schema='task_service'
    )
    op.create_foreign_key(
        'task_assignees_task_id_fkey',
        'task_assignees', ['task_service.tasks.id'],
        ['task_id'], ondelete='CASCADE',
        source_schema='task_service'
    )
    op.alter_column(
        'task_assignees',
        'assigned_at',
        schema='task_service',
        server_default=sa.text("timezone('UTC', CURRENT_TIMESTAMP)")
    )



