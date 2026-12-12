# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_auto_confirm.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from app.core.background import spawn
from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.chat import ChatConversation, ChatMessage
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.services import account_proxy, funpay_support
logger = logging.getLogger(__name__)
MIN_AGE = timedelta(hours=24)
MAX_AGE = timedelta(days=60)
RESEND_AFTER = timedelta(days=7)
MAX_PER_TICKET = 40
RUN_HOUR_MSK = 12
MSK = timezone(timedelta(hours=3))
DELIVERED = {OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value}
_THANKS_WORDS = {'продавец', 'okay', 'получила', 'thank', '+rep', 'быстро', 'отлично', 'топ', 'спасибки', 'ок', 'спс', 'пришёл', 'норм', 'большое', 'круто', 'все', 'сяб', 'кайф', 'получил', 'thx', 'you', 'огромное', 'ty', 'ok', 'thanks', 'тебе', 'пришел', 'да', 'класс', 'пришло', 'и', 'благодарю', 'работает', 'супер', 'спасибо', 'получили', 'хорошо', 'вам', 'лучшие', 'лучший', 'окей', '+', 'всё', 'респект'}
_WORD_RE = re.compile('\\+rep|\\+|[a-zа-яё]+', re.IGNORECASE)
_DISPUTE_RE = re.compile('спор|арбитраж|возврат|refund|dispute', re.IGNORECASE)
def _state_path() -> Path:
    return Path(settings.DATA_DIR) / 'funpay_auto_confirm.json'
def _load_state() -> Dict[str, Any]:
    try:
        data = json.loads(_state_path().read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return data
        else:
            return {}
    except (OSError, ValueError):
        return {}
def _save_state(state: Dict[str, Any]) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)
def _now() -> datetime:
    return datetime.now(timezone.utc)
def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
def is_thanks(text: str) -> bool:
    words = _WORD_RE.findall((text or '').lower())
    return all((w in _THANKS_WORDS for w in words))
def classify(fp_order: Dict[str, Any], our: Optional[Order], buyer_texts: List[str], asked_at: Optional[datetime], now: datetime, chat_read: bool=True) -> Tuple[str, str]:
    if fp_order.get('status') != 'paid':
        return ('skip', tr('уже закрыт или возврат'))
    else:
        created = _utc(fp_order.get('created_at'))
        if created is None or now - created < MIN_AGE:
            return ('skip', tr('меньше суток'))
        else:
            if now - created > MAX_AGE:
                return ('skip', tr('старше 2 месяцев — только вручную'))
            else:
                if asked_at and now - asked_at < RESEND_AFTER:
                    return ('skip', tr('уже просили {value:%d.%m}', value=asked_at.astimezone(MSK)))
                else:
                    if our is None:
                        return ('skip', tr('не через панель'))
                    else:
                        if our.status not in DELIVERED:
                            return ('skip', tr('панель не выдала товар'))
                        else:
                            complaints = [t for t in buyer_texts if not is_thanks(t)]
                            if complaints:
                                return ('ambiguous', tr('покупатель писал: «{item}»', item=complaints[(-1)][:80]))
                            else:
                                if not chat_read:
                                    return ('ambiguous', tr('чат покупателя не дочитан панелью — проверьте его сами'))
                                else:
                                    return ('clear', tr('выдано, покупатель молчит или благодарит'))
async def _chat_read(db: Any, account_id: int, order: Order) -> bool:
    q = select(ChatConversation).where(ChatConversation.marketplace == 'funpay', ChatConversation.marketplace_account_id == account_id)
    if order.customer_name:
        q = q.where(ChatConversation.buyer_name == order.customer_name)
    else:
        q = q.join(ChatMessage, ChatMessage.conversation_id == ChatConversation.id).where(ChatMessage.order_id == order.id)
    conv = (await db.execute(q.limit(1))).scalars().first()
    if conv is None:
        return False
    else:
        last = (await db.execute(select(ChatMessage.content).where(ChatMessage.conversation_id == conv.id).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(1))).scalar()
        if last is None:
            return False
        else:
            preview, stored = (_flat(conv.last_message_text), _flat(last))
            if not preview or not stored:
                return True
            else:
                return stored.startswith(preview) or preview.startswith(stored[:len(preview)])
def _flat(text: Optional[str]) -> str:
    return ' '.join((text or '').split()).rstrip('.…')[:200]
async def _buyer_texts(db: Any, account_id: int, order: Order) -> List[str]:
    since = _utc(order.created_at) or _now() - timedelta(days=30)
    q = select(ChatMessage.sender_type, ChatMessage.content).join(ChatConversation, ChatConversation.id == ChatMessage.conversation_id).where(ChatConversation.marketplace == 'funpay', ChatConversation.marketplace_account_id == account_id, ChatMessage.sender_type.in_(('buyer', 'system')), ChatMessage.created_at >= since)
    if order.customer_name:
        q = q.where(ChatConversation.buyer_name == order.customer_name)
    else:
        q = q.where(ChatMessage.order_id == order.id)
    out = []
    for sender, text in (await db.execute(q)).all():
        if not text:
            continue
        else:
            if sender == 'buyer':
                out.append(text)
            else:
                if _DISPUTE_RE.search(text):
                    out.append(text)
    return out
async def plan(account_id: int) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.plan: Failure: Different control flow
    from app.connectors.funpay import FunPayConnector
    async with async_session_factory() as db:
        account = await db.get(MarketplaceAccount, account_id)
        if account is None or account.marketplace != 'funpay':
            raise funpay_support.FunPaySupportError(tr('Аккаунт FunPay не найден'))
        else:
            key = (decrypt_secret(account.credentials_encrypted) or '').strip()
            proxy = await account_proxy.proxy_url(db, account)
            async with FunPayConnector(golden_key=key, proxy=proxy) as conn:
                fp_orders = await conn.fetch_all_orders()
            asked = _load_state().get(str(account_id), {})
            now = _now()
            out = {'clear': [], 'ambiguous': [], 'skip': []}
            open_orders = [o for o in fp_orders if o.get('status') == 'paid']
            codes = [str(o.get('id')) for o in open_orders]
            if codes:
                ours = {o.external_order_id: o for o in (await db.execute(select(Order).where(Order.marketplace == 'funpay', Order.external_order_id.in_(codes)))).scalars()}
            for fo in open_orders:
                code = str(fo.get('id'))
                our = ours.get(code)
                texts = await _buyer_texts(db, account_id, our) if our is not None else []
                asked_at = _utc(datetime.fromisoformat(asked[code])) if code in asked else None
                chat_read = await _chat_read(db, account_id, our) if our is not None else False
                bucket, why = classify(fo, our, texts, asked_at, now, chat_read=chat_read)
                created = _utc(fo.get('created_at'))
                out[bucket].append({'code': code, 'buyer': fo.get('customer_name') or '', 'title': our.product_name if our else None or fo.get('title') or '', 'price': fo.get('price') or created.isoformat() if created else None, 'created_at': await fo.get('<Code311 code object is_thanks at 0x11b293ce0, file app/services/funpay_auto_confirm.py>, line 133'), 'why': why})
                out['clear'] = out['clear'][:MAX_PER_TICKET]
                out['ambiguous'] = out['ambiguous'][:MAX_PER_TICKET]
                return {'account_id': account_id, 'account': account.name, **out}
def ticket_text(clear: List[Dict[str, Any]], ambiguous: List[Dict[str, Any]]) -> str:
    lines = ['Здравствуйте! Прошу подтвердить заказы, покупатели не нажали «Подтвердить».', '']
    lines.append('1. Покупатели забыли подтвердить заказ (товар выдан автоматически, претензий в чате нет):')
    lines += [f"#{o['code']}" for o in clear] or ['—']
    if ambiguous:
        lines += ['', '2. Неоднозначные (покупатель писал в чат после выдачи, просьба посмотреть):']
        lines += [f"#{o['code']}" for o in ambiguous]
    lines += ['', 'Спасибо!']
    return '\n'.join(lines)
async def send(account_id: int, include_ambiguous: bool=True) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.send: Failure: Compilation Error
    p = await plan(account_id)
    clear, ambiguous = (p['clear'], p['ambiguous'] if include_ambiguous else [])
    if not clear:
        return {**p, 'sent': False, 'ticket': None, 'reason': tr('нет заказов для первого списка')}
    else:
        async with async_session_factory() as db:
            pass
        account = await db.get(MarketplaceAccount, account_id)
        assert account is not None
        key = (decrypt_secret(account.credentials_encrypted) or '').strip()
        proxy = await account_proxy.proxy_url(db, account)
                values = dict(funpay_support.FORGOT_CONFIRM['values'])
                values['ticket[fields][2]'] = ', '.join((f"#{o['code']}" for o in clear))
                ticket = await funpay_support.create(account_id, key, proxy, funpay_support.FORGOT_CONFIRM['category'], values, ticket_text(clear, ambiguous))
                state = _load_state()
                mine = state.setdefault(str(account_id), {})
                stamp = _now().isoformat()
                for o in clear + ambiguous:
                    mine[o['code']] = stamp
                cutoff = _now() - timedelta(days=60)
                state[str(account_id)] = {k: v for k, v in mine.items() if _utc(datetime.fromisoformat(v)) > cutoff}
                _save_state(state)
                logger.warning('[FunPayAutoConfirm] account %s: ticket #%s, %s clear + %s ambiguous', account_id, ticket['id'], len(clear), len(ambiguous))
                return {**p, 'sent': True, 'ticket': ticket['id'], 'reason': ''}
async def _notify(result: Dict[str, Any]) -> None:
    from app.services.telegram_notifier import TOPIC_INFO, TelegramNotifier
    if not result.get('sent'):
        return
    else:
        await TelegramNotifier.send_message(tr('📨 FunPay ({account}): заявка #{ticket} в поддержку — подтвердить {count} заказ(ов)', account=result['account'], ticket=result['ticket'], count=len(result['clear'])) + (tr(', ещё {count} неоднозначных', count=len(result['ambiguous'])) if result['ambiguous'] else ''), topic=TOPIC_INFO)
class FunPayAutoConfirm:
    _loop_task: Optional['asyncio.Task[Any]'] = None
    last_run: Dict[str, Any] = {}
    @classmethod
    async def run_once(cls) -> Dict[str, Any]:
        async with async_session_factory() as db:
            ids = [i for i, in (await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active == True))).all()]
        results = {}
        for acc_id in ids:
            try:
                r = await send(acc_id)
                results[str(acc_id)] = {k: r.get(k) for k in ['sent', 'ticket', 'reason']} | {'clear': len(r['clear']), 'ambiguous': len(r['ambiguous'])}
                await _notify(r)
            except Exception as e:
                logger.warning('[FunPayAutoConfirm] account %s: %s', acc_id, e)
                results[str(acc_id)] = {'sent': False, 'error': str(e)[:300]}
            await asyncio.sleep(5)
        cls.last_run = {'at': _now().isoformat(), 'accounts': results}
        state = _load_state()
        state['_last_run'] = cls.last_run
        _save_state(state)
        return cls.last_run
    @classmethod
    def _due(cls, now: datetime) -> bool:
        if not getattr(settings, 'FUNPAY_AUTO_CONFIRM', False):
            return False
        else:
            msk = now.astimezone(MSK)
            if msk.hour < RUN_HOUR_MSK:
                return False
            else:
                last = (_load_state().get('_last_run') or {}).get('at')
                return not last or datetime.fromisoformat(last).astimezone(MSK).date() < msk.date()
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayAutoConfirm._loop: Failure: Compilation Error
        await asyncio.sleep(300)
            try:
                if cls._due(_now()):
                    await cls.run_once()
            except Exception as e:
                logger.warning('[FunPayAutoConfirm] loop: %s', e)
                await asyncio.sleep(600)
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='funpay_auto_confirm')
    @classmethod
    async def stop(cls) -> None:
        if cls._loop_task is not None:
            cls._loop_task.cancel()
            cls._loop_task = None
def status() -> Dict[str, Any]:
    return {'enabled': bool(getattr(settings, 'FUNPAY_AUTO_CONFIRM', False)), 'run_hour_msk': RUN_HOUR_MSK, 'min_age_hours': int(MIN_AGE.total_seconds() // 3600), 'last_run': _load_state().get('_last_run')}