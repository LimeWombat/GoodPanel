# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/quick_actions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.ggsel_client import GGselClient
from app.core.crypto import decrypt_secret
from app.core.i18n import tr, tr_key
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
from app.services import business_rules, supplier_modules
from app.services.fx_rate_service import get_usd_rub_for_cost
from app.services.ggsel_live_offers import all_offers as _all_offers
from app.services.ggsel_price_guard_hand import hold_hand_priced
from app.services.ggsel_repricer_skip import hand_price_reasons, manual_skip
from app.services.lot_visibility import SELLABLE_STATUSES, offer_id_of
logger = logging.getLogger(__name__)
CATEGORY_LABELS = {'steam_gifts': tr_key('Подарки Steam'), 'gamekeys': tr_key('Ключи'), 'giftcards': tr_key('Карты'), 'mobile': tr_key('Мобильные'), 'steam_topup': tr_key('Пополнение Steam'), 'telegram': 'Telegram'}
def category_labels() -> Dict[str, str]:
    return {key: tr(label) for key, label in CATEGORY_LABELS.items()}
VISIBLE_STATUSES = ('published', 'active', 'paused_out_of_stock')
RESTORE_STATUSES = ('paused',)
LOSS_STATUSES = ('paused_loss',)
def _pct(text: float) -> str:
    return f'{text:.1f}'.rstrip('0').rstrip('.')
def vet_plan(plan: Any) -> List[str]:
    reasons = [plan.skipped] if plan.skipped else []
    reasons += plan.held
    reasons += plan.unverified
    for row in plan.rows:
        net = row.get('net_pct')
        raw_min = row.get('min_net_pct')
        need = business_rules.floor_pct() if raw_min is None else float(raw_min)
        if net is None:
            reasons.append(tr('«{label}»: цена Nova не подтверждена', label=row['label']))
        else:
            if net < need - 0.05:
                reasons.append(tr('«{label}»: {new:.0f} ₽ дают {_pct}% чистыми, нужно от {value:.0f}%', label=row['label'], new=row['new'], _pct=_pct(net), value=need))
    if not plan.rows and (not plan.skipped):
            reasons.append(tr('нет цен для проверки'))
    return reasons
@dataclass
class Verdict:
    lot_id: Optional[int]
    offer_id: str
    title: str
    status: str
    category: str = ''
    reasons: List[str] = field(default_factory=list)
    price_changes: List[str] = field(default_factory=list)
    ok: bool = False
    done: bool = False
    note: str = ''
    def as_row(self) -> Dict[str, Any]:
        if self.done:
            verdict = 'done'
        else:
            if self.ok:
                verdict = 'ok'
            else:
                verdict = 'blocked'
        return {'offer_id': self.offer_id, 'lot_id': self.lot_id, 'title': self.title, 'status': self.status, 'category': tr(CATEGORY_LABELS.get(self.category, self.category)), 'verdict': verdict, 'reasons': self.reasons, 'price_changes': self.price_changes, 'note': self.note}
def detect_category(lot: ClonedLot) -> str:
    if not supplier_modules.available():
        return str(lot.category_type or '')
    else:
        from app.services.nova_watchdog_service import NovaWatchdogService
        return NovaWatchdogService._detect_category(lot)
async def load_ggsel(db: AsyncSession, account_id: int) -> tuple[MarketplaceAccount, GGselClient]:
    acc = await db.get(MarketplaceAccount, account_id)
    if not acc:
        raise LookupError(tr('Аккаунт не найден'))
    else:
        if acc.marketplace != 'ggsel':
            raise ValueError(tr('Эта операция пока работает только для GGSel'))
        else:
            if not acc.credentials_encrypted:
                raise ValueError(tr('У аккаунта нет ключа GGSel'))
            else:
                return (acc, GGselClient(api_key=decrypt_secret(acc.credentials_encrypted)))
async def lots_by_offer(db: AsyncSession, account_id: int, statuses: Optional[Sequence[str]]=None, category: Optional[str]=None) -> Dict[str, ClonedLot]:
    query = select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.target_lot_id.like('%-GG%'))
    if statuses:
        query = query.where(ClonedLot.status.in_(tuple(statuses)))
    else:
        query = query.where(ClonedLot.status != 'deleted')
    found = {}
    for lot in (await db.execute(query)).scalars().all():
        if category and category != 'all' and (detect_category(lot) != category):
                    continue
        oid = offer_id_of(lot.target_lot_id or '')
        if oid not in found or lot.status in SELLABLE_STATUSES:
            found[oid] = lot
    return found
async def _own_offer_ids(db: AsyncSession, offer_ids: List[str]) -> set:
    if not offer_ids:
        return set()
    else:
        if not supplier_modules.available():
            return set(offer_ids)
        else:
            rows = await db.execute(select(Product.ggsel_offer_id).where(Product.ggsel_offer_id.in_(offer_ids)))
            return {str(r) for r in rows.scalars().all() if r}
async def vet_offers(db: AsyncSession, client: GGselClient, account_id: int, offer_ids: Iterable[str], *, apply_prices: bool, progress: Optional[Any]=None) -> List[Verdict]:
    # ***<module>.vet_offers: Failure: Different control flow
    wanted = [str(o) for o in offer_ids]
    verdicts = []
    if not wanted:
        return verdicts
    else:
        live = {str(o.get('id')): o for o in await _all_offers(client)}
        lots = {}
        rows = (await db.execute(select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.target_lot_id.like('%-GG%'), ClonedLot.status != 'deleted'))).scalars().all()
        for lot in rows:
            oid = offer_id_of(lot.target_lot_id or '')
            if oid in wanted and (not oid in lots or lot.status in SELLABLE_STATUSES):
                    lots[oid] = lot
        usd_rub = await get_usd_rub_for_cost()
        from app.services.ggsel_category_min import load_min_prices
        min_prices = await load_min_prices()
        own = await _own_offer_ids(db, [oid for oid in wanted if oid not in lots])
        nova = None
        for n, oid in enumerate(wanted):
            if progress:
                progress(n, len(wanted), '')
            lot, offer = (lots.get(oid), live.get(oid))
            v = Verdict(lot.id if lot else None, oid, (lot.game_name if lot else '') or tr('оффер {oid}', oid=oid), lot.status if lot else '—')
            verdicts.append(v)
            if lot is None or manual_skip(lot.id):
                if offer is not None and (lot is not None or oid in own):
                    v.reasons = hand_price_reasons(offer, min_prices)
                    v.ok = not v.reasons
                else:
                    v.reasons.append(tr('оффера нет в базе: цену проверить нечем'))
                    continue
            else:
                if not supplier_modules.available():
                    v.reasons.append(tr('оффера нет в базе: цену проверить нечем'))
                    continue
                else:
                    v.category = detect_category(lot)
                    if offer is None:
                        v.reasons.append(tr('оффер не найден на GGSel'))
                        continue
                    else:
                        from app.connectors.nova_gifts_client import NovaGiftsClient
                        from app.services.ggsel_price_guard import _MemoNova
                        from app.services.ggsel_repricer import GGselRefusal, _save_to_lot, apply_plan, plan_offer
                        if nova is None:
                            nova = _MemoNova(NovaGiftsClient())
                        try:
                            plan = await plan_offer(client, nova, lot, offer, usd_rub, min_prices)
                        except Exception as e:
                            logger.warning(f'[QuickActions] plan for offer {oid} failed: {e}', exc_info=True)
                            v.reasons.append(tr('не удалось посчитать цену: {e}', e=e))
                        else:
                            v.reasons = vet_plan(plan)
                            v.price_changes = [tr('{label}: {old:.2f} → {new:.2f} ₽ ({_pct}% чистыми)', label=r['label'], old=r['old'], new=r['new'], _pct=_pct(r['net_pct'])) for r in plan.rows if r['old'] != r['new'] and r['net_pct'] is not None]
                            if v.reasons:
                                continue
                            else:
                                v.ok = True
                                if apply_prices and plan.changed:
                                        try:
                                            confirmed = await apply_plan(client, plan)
                                        except GGselRefusal as e:
                                            v.ok = False
                                            v.reasons.append(e.reason())
                                            pass
                                        else:
                                            if confirmed:
                                                _save_to_lot(lot, plan)
                                                await db.commit()
                                            else:
                                                v.ok = False
                                                v.reasons.append(tr('GGSel не подтвердил новые цены после повтора'))
        return await hold_hand_priced(client, lots, verdicts, live, usd_rub, progress)
def _no_supplier_report() -> Dict[str, Any]:
    return {'summary': [tr('Поставщик не подключён: пересчитывать и проверять по его ценам нечего.')], 'counts': {}, 'rows': [], 'sections': []}
LIVE_LIST_FROM = 20
async def switch_offers(db: AsyncSession, client: GGselClient, verdicts: List[Verdict], *, activate: bool, new_status: str) -> None:
    todo = [v for v in verdicts if v.ok and (not v.done)]
    if not todo:
        return
    else:
        if not activate:
            for v in todo:
                lot = await db.get(ClonedLot, v.lot_id) if v.lot_id else None
                if lot is not None:
                    lot.status = new_status
            await db.commit()
        live = {str(o.get('id')): str(o.get('status') or '') for o in await _all_offers(client)} if len(todo) > LIVE_LIST_FROM else None
        outcome = await client.toggle_offers([int(v.offer_id) for v in todo], activate, live_status=live, allow_hidden=True)
        for v in todo:
            reason = outcome.get(int(v.offer_id), tr('GGSel не ответил по этому офферу'))
            if reason == '':
                v.done = True
                lot = await db.get(ClonedLot, v.lot_id) if v.lot_id else None
                if lot is not None:
                    lot.status = new_status
            else:
                v.ok = False
                v.reasons.append(tr('GGSel не переключил: {reason}', reason=reason))
        await db.commit()
def summarize(verdicts: List[Verdict], apply: bool, what: str) -> Dict[str, Any]:
    ready = sum((1 for v in verdicts if v.ok or v.done))
    done = sum((1 for v in verdicts if v.done))
    blocked = len(verdicts) - ready
    if apply:
        lines = [tr('{what}: выполнено {done} из {count}, не прошло {blocked}.', what=what, done=done, count=len(verdicts), blocked=blocked)]
    else:
        lines = [tr('Только просмотр, ничего не изменено. {what}: пройдёт {ready} из {count}, остановлено {blocked}.', what=what, ready=ready, count=len(verdicts), blocked=blocked)]
    return {'summary': lines, 'counts': {'total': len(verdicts), 'ready': ready, 'done': done, 'blocked': blocked}, 'rows': [v.as_row() for v in verdicts], 'sections': []}
async def hide_category(db: AsyncSession, account_id: int, category: str, apply: bool, progress: Any) -> Dict[str, Any]:
    _, client = await load_ggsel(db, account_id)
    lots = await lots_by_offer(db, account_id, VISIBLE_STATUSES, category)
    label = tr(CATEGORY_LABELS.get(category, category))
    verdicts = []
    live = {str(o.get('id')): o for o in await _all_offers(client)}
    for oid, lot in lots.items():
        v = Verdict(lot.id, oid, lot.game_name or tr('оффер {oid}', oid=oid), lot.status, category, ok=True)
        if oid not in live:
            v.ok = False
            v.reasons.append(tr('оффер не найден на GGSel'))
        verdicts.append(v)
    if apply:
        await switch_offers(db, client, verdicts, activate=False, new_status='paused')
    progress(len(verdicts), len(verdicts), '')
    return summarize(verdicts, apply, tr('Скрыть «{label}»', label=label))
async def restore_lots(db: AsyncSession, account_id: int, category: Optional[str], statuses: Sequence[str], apply: bool, progress: Any, what: str) -> Dict[str, Any]:
    _, client = await load_ggsel(db, account_id)
    lots = await lots_by_offer(db, account_id, statuses, category)
    verdicts = await vet_offers(db, client, account_id, list(lots), apply_prices=apply, progress=progress)
    if apply:
        await switch_offers(db, client, verdicts, activate=True, new_status='published')
    return summarize(verdicts, apply, what)
async def reprice_now(db: AsyncSession, account_id: int, category: Optional[str], apply: bool, progress: Any) -> Dict[str, Any]:
    # ***<module>.reprice_now: Failure: Compilation Error
    if not supplier_modules.available():
        return _no_supplier_report()
    else:
        from app.services.ggsel_repricer import PRICED_STATUSES, GGselRepricer
        await load_ggsel(db, account_id)
        only = None
        if category and category != 'all':
            only = list(await lots_by_offer(db, account_id, PRICED_STATUSES, category))
            if not only:
                return {'summary': [tr('В категории «{value}» нет лотов.', value=tr(CATEGORY_LABELS.get(category, category)))], 'counts': {}, 'rows': [], 'sections': []}
        report = await GGselRepricer.run_once(apply=apply, only_offers=only, account_id=account_id, progress=progress)
        rows = [{'offer_id': o['offer_id'], 'lot_id': o['lot_id'], 'title': o['title'], 'status': '', 'category': '', 'verdict': 'done' if apply else 'ok', 'reasons': [], 'price_changes': [tr('{value}: {old:.2f} → {new:.2f} ₽', value=r['label'] or tr('цена')), old=r['old'], new=r['new']) for r in o['rows']]
        if apply:
            head = tr('Пересчёт: подтверждено на GGSel {confirmed} из {count}, не подтверждено {count2}.', confirmed=report['confirmed'], count=len(report['offers']), count2=len(report['failed']))
        else:
            head = tr('Только просмотр, ничего не отправлено. К изменению {count} из {checked} проверенных офферов.', count=len(report['offers']), checked=report['checked'])
        return {'summary': [head], 'counts': {'total': report['checked'], 'ready': len(report['offers']), 'done': report['confirmed'], 'blocked': len(report['failed']) + len(report['errors'])}, 'rows': rows, 'sections': [{'title': tr('Удержано для владельца (рост больше ×2)'), 'lines': report['failed'][:200]}, {'title': tr('Не удалось проверить'), 'lines': (report['unverified'] + report['errors'])[:200]}, {'title': tr('Пропущено'), 'lines': report['skipped'][:200]}]}
async def check_now(db: AsyncSession, account_id: int, apply: bool, progress: Any) -> Dict[str, Any]:
    # ***<module>.check_now: Failure: Different bytecode
    if not supplier_modules.available():
        return _no_supplier_report()
    else:
        from app.services.ggsel_price_guard import GGselPriceGuard
        await load_ggsel(db, account_id)
        progress(0, 1, tr('Сторож цен проверяет офферы…'))
        report = await GGselPriceGuard.run_once(apply=apply)
        progress(1, 1, '')
        loss, thin = (report['loss_paused'], report['thin'])
        if apply:
            head = tr('Проверка: убыточных выключено {count}, тонких (ниже 20%) {count2}.', count=len(loss), count2=len(thin))
        else:
            head = tr('Только просмотр, ничего не выключено. Убыточных {count}, тонких (ниже 20%) {count2}.', count=len(loss), count2=len(thin))
        return {'summary': [head, tr('Проверено офферов: {checked}.', checked=report['checked'])], 'counts': {'total': report['checked'], 'ready': len(loss), 'done': len(loss) if apply else 0, 'blocked': len(report['errors'])}, 'rows': [], 'sections': [{'title': tr('Убыточные (прибыль ниже 10%)'), 'lines': loss[:200]}, {'title': tr('Тонкие (прибыль от 10% до 20%)'), 'lines': thin[:200]}, {'title': tr('Не удалось проверить'), 'lines': (report['unverified'] + report['errors'])[:200]}]}
async def sync_variants_now(db: AsyncSession, account_id: int, category: Optional[str], apply: bool, progress: Any) -> Dict[str, Any]:
    # ***<module>.sync_variants_now: Failure: Different control flow
    from app.services.ggsel_variant_sync import SYNC_STATUSES as sellable
    from app.services.ggsel_variant_sync import GGselVariantSync
    await load_ggsel(db, account_id)
    only = None
    if category and category != 'all':
        only = list(await lots_by_offer(db, account_id, sellable, category))
        if not only:
            return {'summary': [tr('В категории нет лотов.')], 'counts': {}, 'rows': [], 'sections': []}
    report = await GGselVariantSync.run_once(apply=apply, only_offers=only, account_id=account_id, progress=progress)
    verb = {'hide': tr('скрыть'), 'restore': tr('вернуть')}
    rows = [{'offer_id': o['offer_id'], 'lot_id': o['lot_id'], 'title': o['title'], 'status': '', 'category': '', 'verdict': 'ok', 'reasons': [] + ([tr('весь оффер на паузу: нет ни одного варианта')] if o['pause_offer'] else []), 'price_changes': [tr('весь оффер на паузу: нет ни одного варианта')] if o['pause_offer'] else [], 'note': ''} for o in report['offers']]
    done = len(report['hidden']) + len(report['restored']) + len(report['paused'])
    if apply:
        head = tr('Варианты: скрыто {count}, возвращено {count2}, офферов на паузе {count3}, не подтверждено {count4}.', count=len(report['hidden']), count2=len(report['restored']), count3=len(report['paused']), count4=len(report['failed']))
    else:
        head = tr('Только просмотр, ничего не изменено. К изменению {count} из {checked} офферов.', count=len(report['offers']), checked=report['checked'])
    if report['refused']:
        head += tr(' ОСТАНОВЛЕНО: {refused}', refused=report['refused'])
    return {'summary': [head], 'counts': {'total': report['checked'], 'ready': 0 if report['refused'] else len(report['offers']), 'done': done, 'blocked': len(report['failed']) + len(report['errors'])}, 'rows': rows, 'sections': [{'title': tr('Не подтверждено GGSel'), 'lines': report['failed'][:200]}, {'title': tr('Не удалось проверить'), 'lines': (report['unverified'] + report['errors'])[:200]}]}