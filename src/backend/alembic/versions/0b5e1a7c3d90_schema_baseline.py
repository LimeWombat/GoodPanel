"""schema baseline: every table as it was before e27fe904eb5e

Revision ID: 0b5e1a7c3d90
Revises:
Create Date: 2026-09-28

Until now the schema came from `Base.metadata.create_all` at startup and the first
migration (e27fe904eb5e) only altered existing tables, so `alembic upgrade head`
could not build a database from nothing. This revision is the new root: it creates
the tables exactly as they were before e27fe904eb5e (reflected from a database built
by create_all at head and downgraded to base), and the old chain continues from it.

Existing databases are already at a later revision, so Alembic never runs this one
for them. Stamp strategy and checks: docs/QUALITY_GUARDRAILS.md, item 12.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0b5e1a7c3d90"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the pre-e27fe904eb5e schema."""
    op.create_table(
        "autoresponder_rules",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("name", sa.VARCHAR(length=100), nullable=False),
        sa.Column("trigger_type", sa.VARCHAR(length=50), nullable=False),
        sa.Column("pattern", sa.VARCHAR(length=255), nullable=False),
        sa.Column("response_template", sa.TEXT(), nullable=False),
        sa.Column("is_active", sa.BOOLEAN(), nullable=False),
        sa.Column("send_telegram_alert", sa.BOOLEAN(), nullable=False),
        sa.Column("priority", sa.INTEGER(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_autoresponder_rules_id", "autoresponder_rules", ["id"], unique=False)
    op.create_table(
        "blacklist_users",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("marketplace", sa.VARCHAR(length=50), nullable=False),
        sa.Column("user_identifier", sa.VARCHAR(length=255), nullable=False),
        sa.Column("reason", sa.TEXT(), nullable=True),
        sa.Column("created_at", sa.DATETIME(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blacklist_users_id", "blacklist_users", ["id"], unique=False)
    op.create_index("ix_blacklist_users_user_identifier", "blacklist_users", ["user_identifier"], unique=False)
    op.create_table(
        "chat_quick_replies",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("title", sa.VARCHAR(length=100), nullable=False),
        sa.Column("shortcut", sa.VARCHAR(length=50), nullable=False),
        sa.Column("content", sa.TEXT(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_quick_replies_id", "chat_quick_replies", ["id"], unique=False)
    op.create_index("ix_chat_quick_replies_shortcut", "chat_quick_replies", ["shortcut"], unique=True)
    op.create_table(
        "chat_settings",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("gemini_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("gemini_api_key", sa.VARCHAR(length=255), nullable=True),
        sa.Column("gemini_model", sa.VARCHAR(length=100), nullable=False),
        sa.Column("gemini_system_prompt", sa.TEXT(), nullable=True),
        sa.Column("sound_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("desktop_notifications_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("auto_pause_autoresponder", sa.BOOLEAN(), nullable=False),
        sa.Column("autoresponder_pause_minutes", sa.INTEGER(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_settings_id", "chat_settings", ["id"], unique=False)
    op.create_table(
        "offline_accounts",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("platform", sa.VARCHAR(length=32), nullable=False),
        sa.Column("game_title", sa.VARCHAR(length=128), nullable=False),
        sa.Column("login", sa.VARCHAR(length=128), nullable=False),
        sa.Column("password_encrypted", sa.VARCHAR(length=512), nullable=False),
        sa.Column("shared_secret", sa.VARCHAR(length=256), nullable=True),
        sa.Column("max_activations_per_day", sa.INTEGER(), nullable=False),
        sa.Column("activations_today", sa.INTEGER(), nullable=False),
        sa.Column("is_active", sa.BOOLEAN(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_offline_accounts_game_title", "offline_accounts", ["game_title"], unique=False)
    op.create_index("ix_offline_accounts_id", "offline_accounts", ["id"], unique=False)
    op.create_index("ix_offline_accounts_platform", "offline_accounts", ["platform"], unique=False)
    op.create_table(
        "plugin_configs",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("plugin_id", sa.VARCHAR(length=64), nullable=False),
        sa.Column("is_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("config_json", sa.TEXT(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plugin_configs_id", "plugin_configs", ["id"], unique=False)
    op.create_index("ix_plugin_configs_plugin_id", "plugin_configs", ["plugin_id"], unique=True)
    op.create_table(
        "products",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("name", sa.VARCHAR(length=255), nullable=False),
        sa.Column("description", sa.TEXT(), nullable=True),
        sa.Column("category", sa.VARCHAR(length=100), nullable=True),
        sa.Column("price", sa.FLOAT(), nullable=False),
        sa.Column("min_price", sa.FLOAT(), nullable=True),
        sa.Column("currency", sa.VARCHAR(length=10), nullable=True),
        sa.Column("is_active", sa.BOOLEAN(), nullable=True),
        sa.Column("auto_delivery", sa.BOOLEAN(), nullable=True),
        sa.Column("min_stock_alert", sa.INTEGER(), nullable=True),
        sa.Column("delivery_template", sa.TEXT(), nullable=True),
        sa.Column("funpay_lot_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("funpay_node_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("digiseller_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("ggsel_offer_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("created_at", sa.DATETIME(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.Column("updated_at", sa.DATETIME(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_products_category", "products", ["category"], unique=False)
    op.create_index("ix_products_id", "products", ["id"], unique=False)
    op.create_index("ix_products_name", "products", ["name"], unique=False)
    op.create_table(
        "proxies",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("name", sa.VARCHAR(length=100), nullable=False),
        sa.Column("protocol", sa.VARCHAR(length=20), nullable=False),
        sa.Column("host", sa.VARCHAR(length=255), nullable=False),
        sa.Column("port", sa.INTEGER(), nullable=False),
        sa.Column("username", sa.VARCHAR(length=100), nullable=True),
        sa.Column("password_encrypted", sa.VARCHAR(length=500), nullable=True),
        sa.Column("is_active", sa.BOOLEAN(), nullable=False),
        sa.Column("latency_ms", sa.FLOAT(), nullable=True),
        sa.Column("last_checked_at", sa.VARCHAR(length=50), nullable=True),
        sa.Column("error_message", sa.VARCHAR(length=500), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proxies_id", "proxies", ["id"], unique=False)
    op.create_table(
        "steam_rental_accounts",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("login", sa.VARCHAR(length=128), nullable=False),
        sa.Column("password_encrypted", sa.VARCHAR(length=512), nullable=False),
        sa.Column("shared_secret", sa.VARCHAR(length=256), nullable=True),
        sa.Column("mafile_json", sa.TEXT(), nullable=True),
        sa.Column("game", sa.VARCHAR(length=64), nullable=False),
        sa.Column("status", sa.VARCHAR(length=32), nullable=False),
        sa.Column("hourly_price", sa.FLOAT(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_steam_rental_accounts_game", "steam_rental_accounts", ["game"], unique=False)
    op.create_index("ix_steam_rental_accounts_id", "steam_rental_accounts", ["id"], unique=False)
    op.create_index("ix_steam_rental_accounts_login", "steam_rental_accounts", ["login"], unique=False)
    op.create_index("ix_steam_rental_accounts_status", "steam_rental_accounts", ["status"], unique=False)
    op.create_table(
        "users",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("email", sa.VARCHAR(length=255), nullable=False),
        sa.Column("username", sa.VARCHAR(length=100), nullable=False),
        sa.Column("hashed_password", sa.VARCHAR(length=255), nullable=False),
        sa.Column("is_active", sa.BOOLEAN(), nullable=False),
        sa.Column("is_superuser", sa.BOOLEAN(), nullable=False),
        sa.Column("funpay_golden_key", sa.VARCHAR(length=255), nullable=True),
        sa.Column("ggsel_api_key", sa.VARCHAR(length=255), nullable=True),
        sa.Column("plati_seller_id", sa.VARCHAR(length=255), nullable=True),
        sa.Column("plati_api_key", sa.VARCHAR(length=255), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_id", "users", ["id"], unique=False)
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("product_id", sa.INTEGER(), nullable=False),
        sa.Column("item_type", sa.VARCHAR(length=50), nullable=False),
        sa.Column("data_encrypted", sa.TEXT(), nullable=False),
        sa.Column("is_reusable", sa.BOOLEAN(), nullable=False),
        sa.Column("status", sa.VARCHAR(length=50), nullable=False),
        sa.Column("reserved_at", sa.DATETIME(), nullable=True),
        sa.Column("sold_at", sa.DATETIME(), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inventory_items_id", "inventory_items", ["id"], unique=False)
    op.create_index("ix_inventory_items_product_id", "inventory_items", ["product_id"], unique=False)
    op.create_index("ix_inventory_items_status", "inventory_items", ["status"], unique=False)
    op.create_table(
        "marketplace_accounts",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("marketplace", sa.VARCHAR(length=50), nullable=False),
        sa.Column("name", sa.VARCHAR(length=100), nullable=False),
        sa.Column("credentials_encrypted", sa.TEXT(), nullable=True),
        sa.Column("seller_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("avatar_url", sa.VARCHAR(length=500), nullable=True),
        sa.Column("proxy_id", sa.INTEGER(), nullable=True),
        sa.Column("is_active", sa.BOOLEAN(), nullable=False),
        sa.Column("auto_raise_lots", sa.BOOLEAN(), nullable=False),
        sa.Column("auto_delivery_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("auto_response_enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("balance", sa.FLOAT(), nullable=False),
        sa.Column("currency", sa.VARCHAR(length=10), nullable=False),
        sa.Column("status_message", sa.VARCHAR(length=255), nullable=True),
        sa.Column("last_sync_at", sa.VARCHAR(length=50), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.ForeignKeyConstraint(["proxy_id"], ["proxies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_marketplace_accounts_id", "marketplace_accounts", ["id"], unique=False)
    op.create_index("ix_marketplace_accounts_marketplace", "marketplace_accounts", ["marketplace"], unique=False)
    op.create_table(
        "rental_sessions",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("account_id", sa.INTEGER(), nullable=False),
        sa.Column("buyer_id", sa.VARCHAR(length=64), nullable=False),
        sa.Column("buyer_username", sa.VARCHAR(length=128), nullable=False),
        sa.Column("order_id", sa.VARCHAR(length=64), nullable=True),
        sa.Column("duration_hours", sa.INTEGER(), nullable=False),
        sa.Column("started_at", sa.DATETIME(), nullable=False),
        sa.Column("expires_at", sa.DATETIME(), nullable=False),
        sa.Column("status", sa.VARCHAR(length=32), nullable=False),
        sa.Column("temporary_password", sa.VARCHAR(length=128), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["steam_rental_accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rental_sessions_buyer_id", "rental_sessions", ["buyer_id"], unique=False)
    op.create_index("ix_rental_sessions_id", "rental_sessions", ["id"], unique=False)
    op.create_index("ix_rental_sessions_order_id", "rental_sessions", ["order_id"], unique=False)
    op.create_index("ix_rental_sessions_status", "rental_sessions", ["status"], unique=False)
    op.create_table(
        "cloned_lots",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("nova_item_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("nova_key_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("game_name", sa.VARCHAR(length=255), nullable=False),
        sa.Column("image_url", sa.VARCHAR(length=500), nullable=True),
        sa.Column("source_marketplace", sa.VARCHAR(length=50), nullable=True),
        sa.Column("source_lot_title", sa.VARCHAR(length=255), nullable=False),
        sa.Column("source_description", sa.TEXT(), nullable=True),
        sa.Column("source_price_rub", sa.FLOAT(), nullable=True),
        sa.Column("source_seller", sa.VARCHAR(length=100), nullable=True),
        sa.Column("wholesale_cost_usd", sa.FLOAT(), nullable=True),
        sa.Column("wholesale_cost_rub", sa.FLOAT(), nullable=True),
        sa.Column("selling_price_rub", sa.FLOAT(), nullable=False),
        sa.Column("projected_margin_rub", sa.FLOAT(), nullable=True),
        sa.Column("projected_margin_pct", sa.FLOAT(), nullable=True),
        sa.Column("target_account_id", sa.INTEGER(), nullable=True),
        sa.Column("target_lot_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("status", sa.VARCHAR(length=50), nullable=True),
        sa.Column("category_type", sa.VARCHAR(length=50), nullable=True),
        sa.Column("auto_delivery_template", sa.TEXT(), nullable=True),
        sa.Column("custom_options", sa.TEXT(), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=True),
        sa.Column("updated_at", sa.DATETIME(), nullable=True),
        sa.ForeignKeyConstraint(["target_account_id"], ["marketplace_accounts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cloned_lots_id", "cloned_lots", ["id"], unique=False)
    op.create_index("ix_cloned_lots_nova_item_id", "cloned_lots", ["nova_item_id"], unique=False)
    op.create_table(
        "orders",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("external_order_id", sa.VARCHAR(length=100), nullable=False),
        sa.Column("marketplace", sa.VARCHAR(length=50), nullable=False),
        sa.Column("marketplace_account_id", sa.INTEGER(), nullable=True),
        sa.Column("product_id", sa.INTEGER(), nullable=True),
        sa.Column("external_product_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("delivered_item_id", sa.INTEGER(), nullable=True),
        sa.Column("customer_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("customer_name", sa.VARCHAR(length=150), nullable=True),
        sa.Column("product_name", sa.VARCHAR(length=255), nullable=True),
        sa.Column("product_image_url", sa.VARCHAR(length=500), nullable=True),
        sa.Column("subcategory", sa.VARCHAR(length=255), nullable=True),
        sa.Column("order_date_str", sa.VARCHAR(length=100), nullable=True),
        sa.Column("total_price", sa.FLOAT(), nullable=False),
        sa.Column("currency", sa.VARCHAR(length=10), nullable=False),
        sa.Column("status", sa.VARCHAR(length=50), nullable=False),
        sa.Column("delivery_payload_delivered", sa.TEXT(), nullable=True),
        sa.Column("error_message", sa.VARCHAR(length=500), nullable=True),
        sa.Column("retry_count", sa.INTEGER(), nullable=True),
        sa.Column("requires_manual", sa.BOOLEAN(), nullable=True),
        sa.Column("buyer_notified_low_balance", sa.BOOLEAN(), nullable=False),
        sa.Column("buyer_notified_delay", sa.BOOLEAN(), nullable=False),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.ForeignKeyConstraint(["delivered_item_id"], ["inventory_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["marketplace_account_id"], ["marketplace_accounts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("delivered_item_id"),
    )
    op.create_index("idx_orders_external_marketplace", "orders", ["external_order_id", "marketplace"], unique=False)
    op.create_index("ix_orders_external_order_id", "orders", ["external_order_id"], unique=True)
    op.create_index("ix_orders_id", "orders", ["id"], unique=False)
    op.create_index("ix_orders_marketplace", "orders", ["marketplace"], unique=False)
    op.create_index("ix_orders_status", "orders", ["status"], unique=False)
    op.create_table(
        "chat_conversations",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("marketplace", sa.VARCHAR(length=50), nullable=False),
        sa.Column("marketplace_account_id", sa.INTEGER(), nullable=True),
        sa.Column("external_chat_id", sa.VARCHAR(length=100), nullable=False),
        sa.Column("buyer_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("buyer_name", sa.VARCHAR(length=150), nullable=False),
        sa.Column("buyer_avatar_url", sa.VARCHAR(length=500), nullable=True),
        sa.Column("order_id", sa.INTEGER(), nullable=True),
        sa.Column("last_message_text", sa.TEXT(), nullable=True),
        sa.Column("last_message_at", sa.DATETIME(), nullable=True),
        sa.Column("unread_count", sa.INTEGER(), nullable=False),
        sa.Column("is_pinned", sa.BOOLEAN(), nullable=False),
        sa.Column("is_archived", sa.BOOLEAN(), nullable=False),
        sa.Column("status", sa.VARCHAR(length=50), nullable=False),
        sa.Column("read_at", sa.DATETIME(), nullable=True),
        sa.Column("autoresponder_paused_until", sa.DATETIME(), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.ForeignKeyConstraint(["marketplace_account_id"], ["marketplace_accounts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_conversations_buyer_id", "chat_conversations", ["buyer_id"], unique=False)
    op.create_index("ix_chat_conversations_external_chat_id", "chat_conversations", ["external_chat_id"], unique=False)
    op.create_index("ix_chat_conversations_id", "chat_conversations", ["id"], unique=False)
    op.create_index("ix_chat_conversations_last_message_at", "chat_conversations", ["last_message_at"], unique=False)
    op.create_index("ix_chat_conversations_marketplace", "chat_conversations", ["marketplace"], unique=False)
    op.create_index(
        "ix_chat_conversations_marketplace_account_id", "chat_conversations", ["marketplace_account_id"], unique=False
    )
    op.create_index("ix_chat_conversations_order_id", "chat_conversations", ["order_id"], unique=False)
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.INTEGER(), nullable=False),
        sa.Column("conversation_id", sa.INTEGER(), nullable=False),
        sa.Column("external_message_id", sa.VARCHAR(length=100), nullable=True),
        sa.Column("sender_type", sa.VARCHAR(length=50), nullable=False),
        sa.Column("sender_name", sa.VARCHAR(length=150), nullable=True),
        sa.Column("content", sa.TEXT(), nullable=False),
        sa.Column("attachments", sa.TEXT(), nullable=True),
        sa.Column("is_read", sa.BOOLEAN(), nullable=False),
        sa.Column("delivery_status", sa.VARCHAR(length=50), nullable=False),
        sa.Column("order_id", sa.INTEGER(), nullable=True),
        sa.Column("created_at", sa.DATETIME(), nullable=False),
        sa.Column("updated_at", sa.DATETIME(), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"], unique=False)
    op.create_index("ix_chat_messages_external_message_id", "chat_messages", ["external_message_id"], unique=False)
    op.create_index("ix_chat_messages_id", "chat_messages", ["id"], unique=False)
    op.create_index("ix_chat_messages_order_id", "chat_messages", ["order_id"], unique=False)


def downgrade() -> None:
    """Drop every table (the database becomes empty)."""
    op.drop_index("ix_chat_messages_order_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_external_message_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_conversation_id", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_conversations_order_id", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_marketplace_account_id", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_marketplace", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_last_message_at", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_id", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_external_chat_id", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_buyer_id", table_name="chat_conversations")
    op.drop_table("chat_conversations")
    op.drop_index("ix_orders_status", table_name="orders")
    op.drop_index("ix_orders_marketplace", table_name="orders")
    op.drop_index("ix_orders_id", table_name="orders")
    op.drop_index("ix_orders_external_order_id", table_name="orders")
    op.drop_index("idx_orders_external_marketplace", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_cloned_lots_nova_item_id", table_name="cloned_lots")
    op.drop_index("ix_cloned_lots_id", table_name="cloned_lots")
    op.drop_table("cloned_lots")
    op.drop_index("ix_rental_sessions_status", table_name="rental_sessions")
    op.drop_index("ix_rental_sessions_order_id", table_name="rental_sessions")
    op.drop_index("ix_rental_sessions_id", table_name="rental_sessions")
    op.drop_index("ix_rental_sessions_buyer_id", table_name="rental_sessions")
    op.drop_table("rental_sessions")
    op.drop_index("ix_marketplace_accounts_marketplace", table_name="marketplace_accounts")
    op.drop_index("ix_marketplace_accounts_id", table_name="marketplace_accounts")
    op.drop_table("marketplace_accounts")
    op.drop_index("ix_inventory_items_status", table_name="inventory_items")
    op.drop_index("ix_inventory_items_product_id", table_name="inventory_items")
    op.drop_index("ix_inventory_items_id", table_name="inventory_items")
    op.drop_table("inventory_items")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_steam_rental_accounts_status", table_name="steam_rental_accounts")
    op.drop_index("ix_steam_rental_accounts_login", table_name="steam_rental_accounts")
    op.drop_index("ix_steam_rental_accounts_id", table_name="steam_rental_accounts")
    op.drop_index("ix_steam_rental_accounts_game", table_name="steam_rental_accounts")
    op.drop_table("steam_rental_accounts")
    op.drop_index("ix_proxies_id", table_name="proxies")
    op.drop_table("proxies")
    op.drop_index("ix_products_name", table_name="products")
    op.drop_index("ix_products_id", table_name="products")
    op.drop_index("ix_products_category", table_name="products")
    op.drop_table("products")
    op.drop_index("ix_plugin_configs_plugin_id", table_name="plugin_configs")
    op.drop_index("ix_plugin_configs_id", table_name="plugin_configs")
    op.drop_table("plugin_configs")
    op.drop_index("ix_offline_accounts_platform", table_name="offline_accounts")
    op.drop_index("ix_offline_accounts_id", table_name="offline_accounts")
    op.drop_index("ix_offline_accounts_game_title", table_name="offline_accounts")
    op.drop_table("offline_accounts")
    op.drop_index("ix_chat_settings_id", table_name="chat_settings")
    op.drop_table("chat_settings")
    op.drop_index("ix_chat_quick_replies_shortcut", table_name="chat_quick_replies")
    op.drop_index("ix_chat_quick_replies_id", table_name="chat_quick_replies")
    op.drop_table("chat_quick_replies")
    op.drop_index("ix_blacklist_users_user_identifier", table_name="blacklist_users")
    op.drop_index("ix_blacklist_users_id", table_name="blacklist_users")
    op.drop_table("blacklist_users")
    op.drop_index("ix_autoresponder_rules_id", table_name="autoresponder_rules")
    op.drop_table("autoresponder_rules")
