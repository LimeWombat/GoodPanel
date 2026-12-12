# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/review_sync.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.models.review import Review
from app.services import ai_review_reply, funpay_auth_alert
logger = logging.getLogger(__name__)
SYNC_EVERY = timedelta(minutes=20)
FULL_EVERY = timedelta(hours=24)
REQUEST_PAUSE = 1.2
FUNPAY_MAX_PAGES = 60
GGSEL_MAX_PAGES = 20
GGSEL_MAX_CARDS = 300
PLATI_MAX_PAGES = 30
NEGATIVE_MAX = 3
MARKETPLACES = ('funpay', 'ggsel', 'digiseller')
PLATI_OFFICE_URL = 'https://my.digiseller.com/inside/responses.asp'
_MSK = timezone(timedelta(hours=3))
def _now() -> datetime:
    return datetime.now(timezone.utc)
def _norm(value: Any) -> Any:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    else:
        return value
def parse_iso(value: Any) -> Optional[datetime]:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_iso: Failure: Compilation Error
    if not value:
        return
    else:
        raw = str(value).strip().replace('Z', '+00:00')
    dt = datetime.fromisoformat(raw)
                                if dt.tzinfo is None:
                                    dt = dt.replace(tzinfo=_MSK)
                                return dt.astimezone(timezone.utc)
        except ValueError:
            for fmt in ['%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M']:
                        dt = datetime.strptime(raw, fmt)
                            except ValueError:
                                    pass
                        return
def funpay_review_date(text: str) -> Optional[datetime]:
    from app.connectors.funpay import parse_funpay_date
    absolute = re.split(',\\s*[^,]*назад\\s*$', (text or '').strip())[0]
    return parse_funpay_date(absolute, default_dt=None) if absolute else None
async def _upsert(db: AsyncSession, account: MarketplaceAccount, rows: List[Dict[str, Any]]) -> List[Review]:
    if not rows:
        return []
    else:
        ids = [r['platform_order_id'] for r in rows]
        existing = {r.platform_order_id: r for r in (await db.execute(select(Review).where(Review.marketplace == account.marketplace, Review.platform_order_id.in_(ids)))).scalars()}
        created = []
        now = _now()
        for row in rows:
            rev = existing.get(row['platform_order_id'])
            if rev is None:
                rev = Review(marketplace=account.marketplace, account_id=account.id, platform_order_id=row['platform_order_id'], external_order_id=row['external_order_id'], text='', buyer_name='', product_title='', first_seen_at=now, updated_at=now, removed=False)
                db.add(rev)
                created.append(rev)
            changed = rev in created or rev.removed
            rev.removed = False
            for key in ['rating', 'text', 'buyer_name', 'product_title', 'review_at']:
                if key in row and row[key] is not None and (_norm(getattr(rev, key)) != _norm(row[key])):
                            setattr(rev, key, row[key])
                            changed = True
            if 'answer_text' in row:
                answer = (row['answer_text'] or '').strip() or None
                if answer != rev.answer_text:
                    rev.answer_text = answer
                    rev.answer_at = row.get('answer_at') or now if answer else None
                    changed = True
            if changed:
                rev.updated_at = now
        await db.flush()
        return created
def _same(rev: Optional[Review], row: Dict[str, Any]) -> bool:
    if rev is None or rev.removed:
        return False
    else:
        if 'answer_text' in row and ((row['answer_text'] or '').strip() or None) != rev.answer_text:
            return False
        else:
            return not ('text' in row and row['text'] != rev.text)
async def _known(db: AsyncSession, marketplace: str, ids: List[str]) -> Dict[str, Review]:
    if not ids:
        return {}
    else:
        rows = await db.execute(select(Review).where(Review.marketplace == marketplace, Review.platform_order_id.in_(ids)))
        return {r.platform_order_id: r for r in rows.scalars()}
async def _mark_removed(db: AsyncSession, account: MarketplaceAccount, seen: Set[str]) -> int:
    rows = (await db.execute(select(Review).where(Review.account_id == account.id, Review.marketplace == account.marketplace, Review.removed == False))).scalars()
    gone = 0
    for rev in rows:
        if rev.platform_order_id not in seen:
            rev.removed = True
            rev.updated_at = _now()
            gone += 1
    return gone
async def funpay_connector(account: MarketplaceAccount):
    from app.services.order_sync_watcher import OrderSyncWatcher
    key = decrypt_secret(account.credentials_encrypted)
    if not key:
        raise RuntimeError(tr('У аккаунта FunPay нет golden_key'))
    else:
        from app.services import account_proxy
        return await OrderSyncWatcher._get_funpay_connector(account.id, key, await account_proxy.proxy_url(None, account))
async def ggsel_client(account: MarketplaceAccount, db: Optional[AsyncSession]=None):
    from app.services.ggsel_client_factory import ggsel_client_for
    return await ggsel_client_for(account, db)
def plati_client(account: MarketplaceAccount):
    from app.services.order_sync_watcher import OrderSyncWatcher
    client = OrderSyncWatcher._plati_client(account)
    if client is None:
        raise RuntimeError(tr('У аккаунта Plati нет Seller ID или API-ключа'))
    else:
        return client
async def _read_funpay(db: AsyncSession, account: MarketplaceAccount, full: bool) -> tuple[List[Dict[str, Any]], bool]:
    # ***<module>._read_funpay: Failure: Different control flow
    conn = await funpay_connector(account)
    rows = []
    token = None
    for page in range(FUNPAY_MAX_PAGES):
        if page:
            await asyncio.sleep(REQUEST_PAUSE)
        items, token = await funpay_auth_alert.observe_failure(account, conn.fetch_reviews_page(token))
        page_rows = [{'platform_order_id': it['order_id'], 'external_order_id': it['order_id'], 'rating': it.get('rating'), 'text': it.get('text') or '', 'buyer_name': it.get('buyer_name') or '', 'product_title': it.get('date_text') or '', 'review_at': funpay_review_date(it.get('date_text') or ''), 'answer_text': it.get('answer')} for it in items]
        rows.extend(page_rows)
        if not token:
            return (rows, True)
        else:
            if not full:
                known = await _known(db, 'funpay', [r['platform_order_id'] for r in page_rows])
                if page_rows:
                    if all((_same(known.get(r['platform_order_id']), r) for r in page_rows)):
                        return (rows, False)
    return (rows, False)
async def _read_ggsel(db: AsyncSession, account: MarketplaceAccount, full: bool) -> tuple[List[Dict[str, Any]], bool]:
    # ***<module>._read_ggsel: Failure: Different control flow
    client = await ggsel_client(account, db)
    complete = True
    cards_left = GGSEL_MAX_CARDS
    rows = []
    for score in [1, 2, 3, 4, 5]:
        for page in range(1, GGSEL_MAX_PAGES + 1):
            await asyncio.sleep(REQUEST_PAUSE)
            items = [it for it in await client.fetch_review_orders(score, page=page) if it.get('id')]
            known = await _known(db, 'ggsel', [str(it['id']) for it in items])
            page_rows = []
            stale = 0
            for it in items:
                oid = str(it['id'])
                rev = known.get(oid)
                answered = bool(it.get('processed_review'))
                if rev is not None and (not rev.removed) and (bool(rev.answer_text) == answered) and (rev.rating == score):
                                page_rows.append({'platform_order_id': oid, 'external_order_id': f'gg-{oid}'})
                                stale += 1
                                continue
                if cards_left <= 0:
                    complete = False
                    continue
                else:
                    cards_left -= 1
                    await asyncio.sleep(REQUEST_PAUSE)
                    card = await client.fetch_web_order(oid)
                    page_rows.append({'platform_order_id': oid, 'external_order_id': f'gg-{oid}', 'rating': int(card.get('review_score') or score), 'text': (card.get('review_text') or '').strip(), 'buyer_name': card.get('buyer_email') or '', 'product_title': it.get('offer_title') or '', 'review_at': parse_iso(card.get('review_send_at')) or '', 'answer_text': card.get('answer_review_text'), 'answer_at': parse_iso(card.get('answer_review_send_at'))})
            rows.extend(page_rows)
            if len(items) < 50:
                break
            else:
                if not full and items and (stale == len(items)):
                            complete = False
                            break
        else:
            complete = False
    return (rows, complete)
async def _read_plati(db: AsyncSession, account: MarketplaceAccount, full: bool) -> tuple[List[Dict[str, Any]], bool]:
    # ***<module>._read_plati: Failure: Different control flow
    client = plati_client(account)
    rows = []
    for page in range(1, PLATI_MAX_PAGES + 1):
        if page > 1:
            await asyncio.sleep(REQUEST_PAUSE)
        data = await client.fetch_reviews(page=page)
        page_rows = [{'platform_order_id': str(r['invoice_id']), 'external_order_id': f"plati-{r['invoice_id']}", 'rating': str(r.get('type') or '').strip(), 'text': r.get('name') or '', 'product_title': parse_iso(r.get('date')), 'review_at': r.get('comment')} for r in data.get('reviews') or []]
        rows.extend(page_rows)
        if page >= int(data.get('totalPages') or 0):
            return (rows, True)
        else:
            if not full:
                known = await _known(db, 'digiseller', [r['platform_order_id'] for r in page_rows])
                if page_rows:
                    if all((_same(known.get(r['platform_order_id']), r) for r in page_rows)):
                        return (rows, False)
    return (rows, False)
READERS = {'funpay': _read_funpay, 'ggsel': _read_ggsel, 'digiseller': _read_plati}
async def _alert(account: MarketplaceAccount, rev: Review) -> None:
    # ***<module>._alert: Failure: Different control flow
    from app.services.telegram_notifier import MARKETPLACE_LABELS, TOPIC_MESSAGES, TelegramNotifier
    stars = '★' * (rev.rating or 0) + '☆' * (5 - (rev.rating or 0)) if rev.rating else ''
    text = tr('⭐ <b>Плохой отзыв на {value}</b> {stars}\nЗаказ: <code>{value2}</code>\n', value=html.escape(MARKETPLACE_LABELS.get(account.marketplace, account.marketplace)), stars=stars, value2=html.escape(rev.platform_order_id)) + (tr('Товар: {value}\n', value=html.escape(rev.product_title[:150])) if rev.product_title else '') + tr('\n<i>{value}</i>\n\nОтветить: панель → «Отзывы»', value=html.escape((rev.text or tr('без текста'))[:600]))
    await TelegramNotifier.send_message(text, topic=TOPIC_MESSAGES)
async def sync_account(account_id: int, full: bool=False) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.sync_account: Failure: Different control flow
    async with async_session_factory() as db:
        account = await db.get(MarketplaceAccount, account_id)
        if account is None or account.marketplace not in READERS:
            return {'account_id': account_id, 'skipped': True}
            had_any = (await db.execute(select(func.count(Review.id)).where(Review.account_id == account.id))).scalar() or 0
            rows, complete = await READERS[account.marketplace](db, account, full or not had_any)
            unique = {r['platform_order_id']: r for r in reversed(rows)}
            created = await _upsert(db, account, list(unique.values()))
            removed = await _mark_removed(db, account, set(unique)) if complete else 0
            await db.commit()
            alerts = [r for r in created if had_any and r.rating is not None and (r.rating <= NEGATIVE_MAX)]
            for rev in alerts:
                try:
                    await _alert(account, rev)
                except Exception:
                    logger.exception('Review alert failed')
                else:
                    pass
            if had_any and created:
                    spawn(ai_review_reply.reply_to_new_reviews([r.id for r in created]), name='ai-review-replies')
            return {'account_id': account.id, 'marketplace': account.marketplace, 'read': len(unique), 'new': len(created), 'removed': removed, 'alerts': len(alerts), 'complete': complete}
class ReviewSync:
    _task: Optional['asyncio.Task[Any]'] = None
    _loop_task: Optional['asyncio.Task[Any]'] = None
    _last_full: Optional[datetime] = None
    state: Dict[str, Any] = {'running': False, 'last_run_at': None, 'accounts': {}}
    @classmethod
    def running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def _broadcast(cls) -> None:
        from app.api.websocket import ws_manager
        await ws_manager.broadcast('reviews:sync', dict(cls.state))
    @classmethod
    async def run_once(cls, full: bool=False) -> Dict[str, Any]:
        # ***<module>.ReviewSync.run_once: Failure: Different control flow
        cls.state['running'] = True
        await cls._broadcast()
        try:
            async with async_session_factory() as db:
                accounts = (await db.execute(select(MarketplaceAccount.id, MarketplaceAccount.marketplace).where(MarketplaceAccount.is_active == True, MarketplaceAccount.marketplace.in_(MARKETPLACES)))).all()
            results = {}
            for acc_id, marketplace in accounts:
                try:
                    results[str(acc_id)] = {**await sync_account(acc_id, full=full), **{'error': None}}
                except Exception as e:
                    logger.warning(f'[ReviewSync] {marketplace} #{acc_id}: {e}')
                    results[str(acc_id)] = {'account_id': acc_id, 'marketplace': marketplace, 'error': str(e)[:300]}
                else:
                    pass
            if full:
                cls._last_full = _now()
            cls.state.update(accounts=results, last_run_at=_now().isoformat())
        except:
            pass
        cls.state['running'] = False
        await cls._broadcast()
        return dict(cls.state)
    @classmethod
    def trigger(cls, full: bool=False) -> bool:
        if cls.running():
            return False
        else:
            cls._task = spawn(cls.run_once(full=full), name='review_sync')
            return True
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.ReviewSync._loop: Failure: Compilation Error
        await asyncio.sleep(240)
            if not cls.running():
                due_full = cls._last_full is None or _now() - cls._last_full >= FULL_EVERY
                cls.trigger(full=due_full)
                await asyncio.sleep(SYNC_EVERY.total_seconds())
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='review_sync_scheduler')
    @classmethod
    async def stop(cls) -> None:
        for t in (cls._loop_task, cls._task):
            if t is not None and (not t.done()):
                    t.cancel()
        cls._loop_task = cls._task = None
class AnswerNotSupported(Exception):
    pass
async def answer_review(db: AsyncSession, rev: Review, text: str) -> Review:
    text = (text or '').strip()
    if not text:
        raise ValueError(tr('Пустой ответ'))
    else:
        account = await db.get(MarketplaceAccount, rev.account_id)
        if account is None:
            raise RuntimeError(tr('Аккаунт площадки удалён из панели'))
        else:
            if rev.marketplace == 'funpay':
                conn = await funpay_connector(account)
                shown = await conn.answer_review(rev.platform_order_id, text)
                rev.answer_text = shown or text
            else:
                if rev.marketplace == 'ggsel':
                    client = await ggsel_client(account)
                    await client.answer_review(rev.platform_order_id, text, edit=bool(rev.answer_text))
                    card = await client.fetch_web_order(rev.platform_order_id)
                    rev.answer_text = (card.get('answer_review_text') or '').strip() or text
                else:
                    raise AnswerNotSupported(tr('Plati не даёт отвечать на отзывы через API — ответ пишется в кабинете Plati'))
            rev.answer_at = _now()
            rev.updated_at = rev.answer_at
            await db.commit()
            return rev
async def delete_answer(db: AsyncSession, rev: Review) -> Review:
    if rev.marketplace != 'funpay':
        raise AnswerNotSupported(tr('Удалить ответ можно только на FunPay; на GGSel его можно изменить'))
    else:
        account = await db.get(MarketplaceAccount, rev.account_id)
        if account is None:
            raise RuntimeError(tr('Аккаунт площадки удалён из панели'))
        else:
            conn = await funpay_connector(account)
            await conn.delete_review_answer(rev.platform_order_id)
            rev.answer_text = None
            rev.answer_at = None
            rev.updated_at = _now()
            await db.commit()
            return rev