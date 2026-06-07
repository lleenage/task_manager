from datetime import datetime

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import DateTime, String, Text, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from task_service.infrastructure.postgres.base import Base


class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    __table_args__ = {"schema": "task_service"}

    task_id: Mapped[int] = mapped_column(
        ForeignKey("task_service.tasks.id", ondelete="CASCADE"),
        primary_key=True
    )
    assignee_email: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
        nullable=False
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
    )

    task: Mapped["Task"] = relationship("Task", back_populates="assignees_rel")

    
class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = {"schema": "task_service"}

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50),
        default="todo",
        server_default="todo",
    )
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
    )
    priority: Mapped[str] = mapped_column(
        String(50),
        default="medium",
        server_default="medium",
    )
    assignees_rel: Mapped[list["TaskAssignee"]] = relationship(
        "TaskAssignee",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin"
    )
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
        onupdate=func.timezone("UTC", func.current_timestamp()),
    )
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)

    comments: Mapped[list["Comment"]] = relationship(
        "Comment", back_populates="task", cascade="all, delete-orphan"
    )
    history: Mapped[list["TaskHistory"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan"
    )
    

class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = {"schema": "task_service"}

    id: Mapped[int] = mapped_column(primary_key = True, autoincrement = True)
    user_name: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.timezone("UTC", func.current_timestamp()),
        onupdate=func.timezone("UTC", func.current_timestamp()),
    )
    task_id: Mapped[int] = mapped_column(
        ForeignKey("task_service.tasks.id", ondelete="CASCADE"),
        nullable=False
    )

    task: Mapped[Task] = relationship("Task", back_populates = "comments")
    
    
class TaskHistory(Base):
    __tablename__ = "task_history"
    __table_args__ = {"schema": "task_service"}

    id : Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("task_service.tasks.id"),
        nullable=False
    )
    changed_by: Mapped[str] = mapped_column(String(255), nullable=False)
    change_type: Mapped[str] = mapped_column(String(50), nullable=False)
    changes: Mapped[dict[dict]] = mapped_column(JSONB, nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=func.timezone("UTC", func.current_timestamp()),
    )

    task: Mapped[Task] = relationship("Task", back_populates = "history")
