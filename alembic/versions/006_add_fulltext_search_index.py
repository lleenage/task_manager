"""add fulltext search index

Revision ID: 006
Revises: 005
Create Date: 2026-06-01 14:26:49.273208

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from task_service.core.config import settings


# revision identifiers, used by Alembic.
revision: str = '006'
down_revision: Union[str, None] = '005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: add fulltext search index."""
    op.execute(f"""
        CREATE INDEX idx_tasks_fulltext
        ON {settings.POSTGRES_SCHEMA}.tasks
        USING GIN(to_tsvector('russian', title || ' ' || description))
    """)

def downgrade() -> None:
    """Downgrade schema: remove fulltext search index."""
    op.drop_index('idx_tasks_fulltext', table_name='tasks', schema=settings.POSTGRES_SCHEMA)