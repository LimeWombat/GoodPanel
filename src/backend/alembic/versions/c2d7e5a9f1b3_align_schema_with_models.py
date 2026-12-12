"""align old databases with the models (indexes, NOT NULL, ON DELETE SET NULL)

Revision ID: c2d7e5a9f1b3
Revises: b7e4a1c9d2f6
Create Date: 2026-09-28

The production database was stamped past e27fe904eb5e without running it, and
some changes were only ever made by create_all, so `alembic check` on a copy of
it showed 12 differences from the models (docs/QUALITY_GUARDRAILS.md, item 12).
Every step here first looks at the database and does nothing when it already
matches, so on a database built by `alembic upgrade head` this revision is a no-op.
"""

from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2d7e5a9f1b3"
down_revision: Union[str, Sequence[str], None] = "b7e4a1c9d2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Names SQLite's unnamed foreign keys get while a table is rebuilt, so they can be dropped.
NAMING = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}

INDEXES = [
    ("ix_cloned_lots_nova_key_id", "cloned_lots", ["nova_key_id"]),
    ("ix_chat_messages_order_id", "chat_messages", ["order_id"]),
    ("idx_orders_external_marketplace", "orders", ["external_order_id", "marketplace"]),
]

# (table, column, value written into existing NULLs before NOT NULL)
NOT_NULL = [
    ("orders", "retry_count", 0),
    ("orders", "requires_manual", 0),
    ("orders", "buyer_notified_low_balance", 0),
    ("orders", "buyer_notified_delay", 0),
    ("chat_settings", "desktop_notifications_enabled", 0),
]

# (table, column, referred table): the foreign key must be ON DELETE SET NULL
SET_NULL_FKS = [
    ("chat_messages", "order_id", "orders"),
    ("cloned_lots", "target_account_id", "marketplace_accounts"),
]


def _column(insp: Any, table: str, name: str) -> dict[str, Any]:
    return next(c for c in insp.get_columns(table) if c["name"] == name)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for name, table, cols in INDEXES:
        if name not in {ix["name"] for ix in insp.get_indexes(table)}:
            op.create_index(name, table, cols, unique=False)

    for table, col, fill in NOT_NULL:
        if _column(insp, table, col)["nullable"]:
            op.execute(sa.text(f"UPDATE {table} SET {col} = :v WHERE {col} IS NULL").bindparams(v=fill))
            with op.batch_alter_table(table) as batch:
                batch.alter_column(col, existing_type=_column(insp, table, col)["type"], nullable=False)

    plati = _column(insp, "users", "plati_seller_id")
    if getattr(plati["type"], "length", None) != 100:
        with op.batch_alter_table("users") as batch:
            batch.alter_column("plati_seller_id", existing_type=plati["type"], type_=sa.String(length=100))

    for table, col, referred in SET_NULL_FKS:
        fk = next(
            (f for f in insp.get_foreign_keys(table) if f["constrained_columns"] == [col]),
            None,
        )
        if fk is not None and (fk.get("options") or {}).get("ondelete", "").upper() == "SET NULL":
            continue
        with op.batch_alter_table(table, naming_convention=NAMING, recreate="always") as batch:
            if fk is not None:
                batch.drop_constraint(fk["name"] or f"fk_{table}_{col}_{referred}", type_="foreignkey")
            batch.create_foreign_key(f"fk_{table}_{col}_{referred}", referred, [col], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    # Nothing to undo: every step only brings an old database to the state the
    # earlier revisions already describe.
    pass
