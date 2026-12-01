"""Pinned Conversations (#116).

A pinned Conversation stays at the top of its owner's list. `pinned_at` is when it was pinned,
or null.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-01
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table app.conversations add column pinned_at timestamptz")


def downgrade() -> None:
    op.execute("alter table app.conversations drop column pinned_at")
