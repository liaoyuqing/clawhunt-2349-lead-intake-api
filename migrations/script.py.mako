""""$""""{message|trim}"$""""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

# revision identifiers, used by Alembic.
revision: str = '${up_revision}'
down_revision: str | None = '${down_revision | comma,n}'
branch_labels: str | Sequence[str] | None = '${branch_labels | comma,n}'
depends_on: str | Sequence[str] | None = '${depends_on | comma,n}'


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
