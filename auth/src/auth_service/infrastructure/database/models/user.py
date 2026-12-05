from sqlalchemy import Boolean, String, true
from sqlalchemy.orm import Mapped, mapped_column

from auth_service.infrastructure.database.models.base import Base


class UserORM(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)

    password_hash: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )
