from alembic import op

revision = "78ac6fb203d1"
down_revision = "f31c728ad901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "chat_sessions_user_id_fkey", "chat_sessions", type_="foreignkey"
    )
    op.drop_constraint(
        "llm_profiles_user_id_fkey", "llm_profiles", type_="foreignkey"
    )


def downgrade() -> None:
    op.create_foreign_key(
        "chat_sessions_user_id_fkey",
        "chat_sessions",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "llm_profiles_user_id_fkey",
        "llm_profiles",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
