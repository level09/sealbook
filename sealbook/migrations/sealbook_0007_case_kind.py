"""A case has a kind: an investigation, one of the Guide's demo cases, or test data.

Lists show investigations first and the others under their own heading. The seeded
demo and search-evaluation cases already on a server are marked by their fixed slugs.
"""

import sqlalchemy as sa
from alembic import op

revision = "sealbook_0007"
down_revision = "sealbook_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "case_record",
        sa.Column("kind", sa.Text(), server_default="case", nullable=False),
    )
    op.execute("UPDATE case_record SET kind = 'demo' WHERE slug LIKE 'case-demo-%'")
    op.execute("UPDATE case_record SET kind = 'test' WHERE slug = 'case-search-eval'")


def downgrade() -> None:
    op.drop_column("case_record", "kind")
