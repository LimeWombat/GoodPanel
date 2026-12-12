# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/catalog.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.models.order import Order, OrderStatus
from app.models.plugin_config import PluginConfig
from app.models.plugin_event import PluginEvent
from app.models.product import Product
from app.plugins.builtin import BUILTIN
from app.plugins.messages import COMMANDS_OFF_KEY, MESSAGES_KEY, OFF_KEY, merge_commands_off, merge_off, merge_texts
from app.plugins.seller import PLUGIN_SOURCE_PREFIX, SellerPlugin
from app.services import licence
logger = logging.getLogger(__name__)
_PLUGINS: Dict[str, SellerPlugin] = {p.manifest.id: p for p in BUILTIN}
def register(plugin: SellerPlugin) -> None:
    _PLUGINS[plugin.manifest.id] = plugin
def unregister(plugin_id: str) -> None:
    _PLUGINS.pop(plugin_id, None)
def get(plugin_id: str) -> Optional[SellerPlugin]:
    return _PLUGINS.get(plugin_id)
def all_plugins() -> List[SellerPlugin]:
    return list(_PLUGINS.values())
def licensed(plugin: SellerPlugin) -> bool:
    return licence.allows(plugin.manifest.module)
def plugin_id_of_source(delivery_source: Optional[str]) -> Optional[str]:
    source = str(delivery_source or '').strip()
    if not source.lower().startswith(PLUGIN_SOURCE_PREFIX):
        return
    else:
        return source[len(PLUGIN_SOURCE_PREFIX):].strip() or None
def is_plugin_source(delivery_source: Optional[str]) -> bool:
    return plugin_id_of_source(delivery_source) is not None
def plugin_id_of(product: Product) -> Optional[str]:
    source = product.delivery_source or ''
    if not source.startswith(PLUGIN_SOURCE_PREFIX):
        return
    else:
        return source[len(PLUGIN_SOURCE_PREFIX):] or None
def plugin_id_of_supplier(supplier_order_id: Optional[str]) -> Optional[str]:
    ref = str(supplier_order_id or '').strip().lower()
    for plugin in _PLUGINS.values():
        if plugin.supplier_prefix and ref.startswith(plugin.supplier_prefix.lower()):
                return plugin.manifest.id
    return
def supplier_prefixes() -> List[str]:
    return [p.supplier_prefix for p in _PLUGINS.values() if p.supplier_prefix]
def normalize_marketplace(name: str) -> str:
    name = (name or '').lower()
    return 'digiseller' if name == 'plati' else name
def product_marketplaces(product: Product) -> List[str]:
    found = []
    if product.funpay_lot_id:
        found.append('funpay')
    if product.ggsel_offer_id:
        found.append('ggsel')
    if product.digiseller_id:
        found.append('digiseller')
    return found
def product_settings(product: Product) -> Dict[str, Any]:
    try:
        data = json.loads(product.plugin_config or '{}')
    except ValueError:
        return {}
    if isinstance(data, dict):
        return data
    else:
        return {}
async def _row(db: AsyncSession, plugin_id: str) -> Optional[PluginConfig]:
    res = await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == plugin_id))
    return res.scalar_one_or_none()
def _secrets(row: Optional[PluginConfig]) -> Dict[str, Any]:
    if row is None or not row.secrets_encrypted:
        return {}
    else:
        try:
            data = json.loads(decrypt_secret(row.secrets_encrypted) or '{}')
        except ValueError:
            logger.warning(f'[Plugins] secrets of «{row.plugin_id}» cannot be read (other ENCRYPTION_KEY?)')
            return {}
        return data if isinstance(data, dict) else {}
def _plain(row: Optional[PluginConfig]) -> Dict[str, Any]:
    if row is None:
        return {}
    else:
        try:
            data = json.loads(row.config_json or '{}')
        except ValueError:
            return {}
        if isinstance(data, dict):
            return data
        else:
            return {}
@dataclass
class PluginState:
    enabled: bool
    settings: Dict[str, Any]
    secrets_set: List[str]
    plain: Dict[str, Any] = field(default_factory=dict)
async def load(db: AsyncSession, plugin: SellerPlugin) -> PluginState:
    row = await _row(db, plugin.manifest.id)
    plain, secrets = (_plain(row), _secrets(row))
    return PluginState(enabled=bool(row and row.is_enabled), settings={**plain, **secrets}, secrets_set=sorted((k for k, v in secrets.items() if v not in (None, ''))), plain=plain)
# return (None, None, None, None, None, None)
async def save(db: AsyncSession, plugin: SellerPlugin, values: Dict[str, Any], enabled: Optional[bool], messages: Optional[Dict[str, Any]], messages_off: Optional[List[str]], commands_off: Optional[List[str]], messages_send: Optional[Dict[str, bool]], commands_send: Optional[Dict[str, bool]]) -> PluginState:
    manifest = plugin.manifest
    row = await _row(db, manifest.id)
    if row is None:
        row = PluginConfig(plugin_id=manifest.id, is_enabled=False, config_json='{}')
        db.add(row)
    plain, secrets = (_plain(row), _secrets(row))
    for f in manifest.settings:
        if f.key not in values:
            continue
        else:
            value = values[f.key]
            if f.kind == 'secret':
                if value is None:
                    secrets.pop(f.key, None)
                else:
                    if str(value).strip():
                        secrets[f.key] = str(value).strip()
            else:
                plain[f.key] = value
    if messages is not None:
        texts = merge_texts(plain.get(MESSAGES_KEY) or {}, messages, manifest.messages)
        if texts:
            plain[MESSAGES_KEY] = texts
        else:
            plain.pop(MESSAGES_KEY, None)
    allowed = {OFF_KEY: {m.key for m in manifest.messages if not m.required}, COMMANDS_OFF_KEY: set(manifest.commands_switchable)}
    for key, changes in [(OFF_KEY, messages_send), (COMMANDS_OFF_KEY, commands_send)]:
        if changes:
            stored = plain.get(key) if isinstance(plain.get(key), list) else []
            now = {k for k in stored if k in allowed[key]}
            for name, send in changes.items():
                if send:
                    now.discard(name)
                else:
                    now.add(name)
            if key == OFF_KEY:
                messages_off = sorted(now)
            else:
                commands_off = sorted(now)
    for key, wanted, kept in [(OFF_KEY, messages_off, lambda v: merge_off(v, manifest.messages)), (COMMANDS_OFF_KEY, commands_off, lambda v: merge_commands_off(v, manifest.commands_switchable))]:
        if wanted is not None:
            kept_list = kept(wanted)
            if kept_list:
                plain[key] = kept_list
            else:
                plain.pop(key, None)
    row.config_json = json.dumps(plain, ensure_ascii=False)
    row.secrets_encrypted = encrypt_secret(json.dumps(secrets, ensure_ascii=False)) if secrets else None
    if enabled is not None:
        row.is_enabled = enabled
    await db.commit()
    return await load(db, plugin)
async def working_plugin(db: AsyncSession, product: Product) -> tuple[Optional[SellerPlugin], str, PluginState | None]:
    pid = plugin_id_of(product)
    if pid is None:
        return (None, '', None)
    else:
        plugin = get(pid)
        if plugin is None or not plugin.manifest.is_open():
            return (None, tr('Плагин «{plugin}» недоступен в этой версии панели.', plugin=pid), None)
        else:
            title = plugin.manifest.title
            if not licensed(plugin):
                return (None, tr('Плагин «{plugin}» не оплачен — купите его в разделе «Плагины».', plugin=title), None)
            else:
                state = await load(db, plugin)
                if not state.enabled:
                    return (None, tr('Плагин «{plugin}» выключен в разделе «Плагины».', plugin=title), None)
                else:
                    return (plugin, '', state)
def processing_where() -> tuple[Any, Any]:
    conds = [Product.delivery_source.like(f'{PLUGIN_SOURCE_PREFIX}%')]
    conds += [Order.supplier_order_id.like(f'{prefix}%') for prefix in supplier_prefixes()]
    return (Order.status == OrderStatus.SUPPLIER_PROCESSING.value, or_(*conds))
async def count_processing(db: AsyncSession) -> int:
    row = await db.execute(select(func.count(Order.id)).outerjoin(Product, Order.product_id == Product.id).where(*processing_where()))
    return int(row.scalar() or 0)
async def any_processing(db: AsyncSession) -> bool:
    return await count_processing(db) > 0
async def prune_events(db: AsyncSession, days: int=30) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    res = await db.execute(delete(PluginEvent).where(PluginEvent.created_at < cutoff, ~((PluginEvent.level == 'state') & PluginEvent.text.like('hold:%'))))
    await db.commit()
    return int(getattr(res, 'rowcount', 0) or 0)
def owner_of(order: Order, product: Optional[Product]) -> tuple[Optional[str], Optional[Product]]:
    pid = plugin_id_of(product) if product is not None else None
    if pid is not None and product is not None:
        return (pid, product)
    else:
        pid = plugin_id_of_supplier(order.supplier_order_id)
        if pid is None:
            return (None, None)
        else:
            return (pid, Product(name=order.product_name or '', delivery_source=f'{PLUGIN_SOURCE_PREFIX}{pid}'))