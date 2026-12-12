# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/site_order_details.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.bounded_cache import set_ttl_entry
from app.core.i18n import effective_lang, tr, tr_key
from app.models.order import Order
logger = logging.getLogger(__name__)
CACHE_SECONDS = 60
CACHE_MAX_ENTRIES = 500
_cache: Dict[Tuple[int, str], Tuple[float, Dict[str, Any]]] = {}
def _cache_put(cache_key: Tuple[int, str], out: Dict[str, Any]) -> None:
    set_ttl_entry(_cache, cache_key, out, CACHE_SECONDS, CACHE_MAX_ENTRIES)
GGSEL_STATUS = {'new': tr_key('Новый'), 'pending': tr_key('Ожидает оплаты'), 'paid': tr_key('Оплачен'), 'completed': tr_key('Выполнен'), 'refunding': tr_key('В процессе возврата'), 'refunded': tr_key('Возвращён'), 'partially_refunded': tr_key('Частично возвращён'), 'canceled': tr_key('Отменён'), 'cancelled': tr_key('Отменён'), 'dispute': tr_key('Спор')}
def _money(value: Any, currency: str) -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return ''
    if currency.upper() == 'USD':
        return f'{amount:,.2f} $'.replace(',', ' ').replace('.', ',')
    else:
        if currency.upper() in ['RUB', 'RUR', '']:
            return f'{amount:,.2f} ₽'.replace(',', ' ').replace('.', ',')
        else:
            return f'{amount:,.2f} {currency}'.replace(',', ' ').replace('.', ',')
def _when(value: Any) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._when: Failure: Compilation Error
    return datetime.fromisoformat(str(value)).strftime('%d.%m.%y %H:%M')
        except (TypeError, ValueError):
                return datetime.strptime(str(value), '%d.%m.%Y %H:%M:%S').strftime('%d.%m.%y %H:%M')
                    except ValueError:
                            return ''
def review_block(data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        rating = int(data.get('review_score') or 0)
    except (ValueError, TypeError):
        rating = 0
    rating = rating if 1 <= rating <= 5 else 0
    text = str(data.get('review_text') or '').strip()
    answer = str(data.get('answer_review_text') or '').strip()
    if rating or text:
        state = 'left'
    else:
        if data.get('review_hidden'):
            state = 'hidden'
        else:
            if 'review_score' in data or 'review_text' in data:
                state = 'none'
            else:
                state = 'unknown'
    return {'state': state, 'rating': rating or None, 'text': text, 'answer': answer}
def _review_labels() -> List[str]:
    return [tr('Отзыв покупателя'), tr('Текст отзыва'), tr('Ответ на отзыв')]
def _rated_review_rows(data: Dict[str, Any]) -> List[Dict[str, str]]:
    score = data.get('review_score')
    try:
        rating = int(score) if score is not None else 0
    except (ValueError, TypeError):
        rating = 0
    text = str(data.get('review_text') or '').strip()
    if 1 <= rating <= 5 or text:
        status = tr('Оставлен') + (f' · {rating}/5 ★' if 1 <= rating <= 5 else '')
    else:
        if data.get('review_hidden'):
            status = tr('Скрыт сайтом')
        else:
            if ('review_score' in data or 'review_text' in data) and score in (None, 0, '0', ''):
                status = tr('Не оставлен')
            else:
                status = tr('Неизвестно')
    rows = [{'label': tr('Отзыв покупателя'), 'value': status}]
    if text:
        rows.append({'label': tr('Текст отзыва'), 'value': text})
    if data.get('answer_review_text'):
        rows.append({'label': tr('Ответ на отзыв'), 'value': str(data['answer_review_text'])})
    return rows
def ggsel_rows(d: Dict[str, Any]) -> Dict[str, Any]:
    cur = str(d.get('currency') or d.get('payment_system_currency_code') or '')
    rows = _rated_review_rows(d)
    def add(label: str, value: Any) -> None:
        if value not in (None, '', []):
            rows.append({'label': label, 'value': str(value)})
    status = str(d.get('status') or '')
    add(tr('Статус на сайте'), tr(GGSEL_STATUS.get(status, status)))
    add(tr('ID товара'), d.get('offer_ggsel_id'))
    add(tr('Количество'), d.get('quantity') if (d.get('quantity') or 1) != 1 else None)
    add(tr('Покупатель'), d.get('buyer_email'))
    add(tr('IP-адрес'), d.get('buyer_ip'))
    add(tr('Способ оплаты'), d.get('payment_system_title'))
    add(tr('Оплата подтверждена'), _when(d.get('paid_at')))
    add(tr('Место покупки'), d.get('offer_category_path'))
    add(tr('Сумма'), _money(d.get('amount'), cur))
    share = d.get('category_commission')
    fee = _money(d.get('category_commission_amount'), cur)
    add(tr('Комиссия GGSel'), f'{fee} ({float(share) * 100:g}%)' if fee and share is not None else fee)
    add(tr('Комиссия платёжной системы'), _money(d.get('payment_system_commission_amount'), cur))
    reward = _money(d.get('seller_reward_amount'), cur)
    add(tr('К зачислению'), f'~{reward}' if reward else '')
    add(tr('Средства доступны после'), _when(d.get('seller_reward_complete_at')))
    promo = (d.get('promo_code') or {}).get('code')
    if promo:
        add(tr('Промокод'), f"{promo} (−{(d.get('promo_code') or {}).get('discount_percent')}%)")
    refund = d.get('refund') or {}
    if refund.get('amount'):
        add(tr('Возвращено'), _money(refund.get('amount'), str(refund.get('currency') or cur)))
    add(tr('Уникальный код'), d.get('unique_code'))
    options = [str(o) for o in d.get('selected_options') or [] if str(o).strip()]
    return {'supported': True, 'site': 'GGSel', 'status': status, 'options': options, 'rows': rows, 'review': review_block(d), 'review_labels': _review_labels()}
def plati_rows(d: Dict[str, Any]) -> Dict[str, Any]:
    rows = []
    def add(label: str, value: Any) -> None:
        if value not in (None, '', []):
            rows.append({'label': label, 'value': str(value)})
    status = str(d.get('invoice_state') or '')
    statuses = {'1': tr('Ожидает оплаты'), '2': tr('Отменён'), '3': tr('Оплачен'), '4': tr('Срок оплаты истёк'), '35': tr('В процессе возврата'), '5': tr('Возвращён')}
    add(tr('Статус на сайте'), statuses.get(status, status))
    add(tr('ID товара'), d.get('item_id'))
    add(tr('Количество'), d.get('cnt_goods') if d.get('cnt_goods') not in (None, 1, 1.0) else None)
    raw_buyer = d.get('buyer_info')
    buyer = raw_buyer if isinstance(raw_buyer, dict) else {}
    add(tr('Покупатель'), buyer.get('email'))
    add(tr('IP-адрес'), buyer.get('ip_address'))
    add(tr('Способ оплаты'), buyer.get('payment_method'))
    add(tr('Оплата подтверждена'), _when(d.get('date_pay')))
    currency = str(d.get('currency_type') or '')
    if currency:
        add(tr('Сумма'), _money(d.get('amount'), currency))
        add(tr('К зачислению'), _money(d.get('profit'), currency))
    add(tr('Промокод'), d.get('promo_code'))
    feedback = d.get('feedback')
    review = tr('Неизвестно')
    if 'feedback' in d and feedback is None:
        review = tr('Не оставлен')
    else:
        if isinstance(feedback, dict):
            if feedback.get('deleted') in [True, 1, '1', 'true']:
                review = tr('Удалён с сайта')
            else:
                kind = feedback.get('feedback_type')
                if kind == 'positive':
                    review = tr('Положительный')
                else:
                    if kind == 'negative':
                        review = tr('Отрицательный')
                    else:
                        review = tr('Оставлен') if feedback.get('feedback') else tr('Не оставлен')
                add(tr('Текст отзыва'), feedback.get('feedback'))
                add(tr('Ответ на отзыв'), feedback.get('comment'))
    rows.insert(0, {'label': tr('Отзыв покупателя'), 'value': review})
    options = []
    for option in d.get('options') or []:
        if not isinstance(option, dict) or option.get('user_data') in (None, ''):
            continue
        else:
            value = str(option['user_data'])
            name = str(option.get('name') or '').strip()
            options.append(f'{name}: {value}' if name else value)
    return {'supported': True, 'site': 'Digiseller', 'status': status, 'options': options, 'rows': rows}
async def details(db: AsyncSession, order: Order) -> Dict[str, Any]:
    # ***<module>.details: Failure: Compilation Error
    return {'supported': False, 'options': [], 'rows': []} if order.marketplace not in ['ggsel', 'digiseller', 'funpay'] else False
        cache_key = (order.id, effective_lang())
        hit = _cache.get(cache_key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
        else:
            from app.services.refund_service import _account, platform_order_id
            from app.services.review_sync import funpay_connector, ggsel_client, plati_client
            account = await _account(db, order)
            number = platform_order_id(order)
            valid_number = number.isalnum() if order.marketplace == 'funpay' else number.isdigit()
            return {'supported': False, 'options': [], 'rows': []} if account is not None and valid_number else {'supported': False, 'options': [], 'rows': []}
                site = {'digiseller': 'Digiseller', 'ggsel': 'GGSel', 'funpay': 'FunPay'}[order.marketplace]
                try:
                    if order.marketplace == 'funpay':
                        from app.connectors.funpay_order_review import fetch_order_review
                        data = await fetch_order_review(await funpay_connector(account), number)
                    else:
                        if order.marketplace == 'digiseller':
                            data = await plati_client(account).fetch_order_info(number)
                        else:
                            data = await (await ggsel_client(account)).fetch_web_order(number)
                except Exception:
                    logger.warning('[SiteOrder] %s order %s not read', site, number, exc_info=True)
                    return {'supported': True, 'site': site, 'error': tr('{site} не ответил, детали с сайта не загружены', site=site), 'options': [], 'rows': []}
                if not data:
                    return {'supported': True, 'site': site, 'error': tr('{site} не отдал заказ', site=site), 'options': [], 'rows': []}
                else:
                    if order.marketplace == 'funpay':
                        out = {'supported': True, 'site': site, 'options': [], 'rows': _rated_review_rows(data), 'review': review_block(data), 'review_labels': _review_labels()}
                    else:
                        out = plati_rows(data) if order.marketplace == 'digiseller' else ggsel_rows(data)
                    _cache_put(cache_key, out)
                    return out