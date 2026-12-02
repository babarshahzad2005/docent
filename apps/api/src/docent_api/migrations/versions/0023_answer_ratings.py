"""Thumbs up or down on an answer (#119).

A rating is kept on the answer's Answer Log entry, beside the full trace of how it was made:
`rating` is up or down, a thumbs-down may say why (`rating_reason`, one of a few fixed
reasons) and add a short `rating_note`, and `rated_at` is when it was last changed. Rating
again replaces it.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-02
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table app.answer_logs
            add column rating text check (rating in ('up', 'down')),
            add column rating_reason text check (
                rating_reason in ('incorrect', 'incomplete', 'unsupported', 'should_answer',
                                  'other')
            ),
            add column rating_note text check (char_length(rating_note) <= 500),
            add column rated_at timestamptz,
            add constraint answer_logs_reason_needs_down check (
                rating = 'down' or (rating_reason is null and rating_note is null)
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table app.answer_logs
            drop constraint answer_logs_reason_needs_down,
            drop column rated_at,
            drop column rating_note,
            drop column rating_reason,
            drop column rating
        """
    )
