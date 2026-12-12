# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_dates.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
logger = logging.getLogger('app.connectors.funpay')
_FUNPAY_NOTICE = re.compile('^(?:Покупатель|Продавец) \\S+ (?:оплатил заказ|подтвердил успешное выполнение заказа|вернул деньги|отправил деньги продавцу|написал отзыв к заказу|изменил отзыв к заказу)|^(?:The )?(?:buyer|seller) \\S+ has (?:paid for order|confirmed|refunded|sent|written|edited)', re.IGNORECASE)
PAID_NOTICE_WORDS = 'оплатил заказ #'
PAID_NOTICE_WORDS_EN = 'paid for order #'
_RU_PAID, _RU_ORDER = (bytes.fromhex(h).decode() for h in ('d0bed0bfd0bbd0b0d182d0b8d0bb', 'd0b7d0b0d0bad0b0d0b7'))
PAID_NOTICE = re.compile(f'{_RU_PAID}\\w*\\s+{_RU_ORDER}|paid\\s+for\\s+order', re.IGNORECASE)
_NOTICE_WORDS = ('подтвердил успешное выполнение заказа', PAID_NOTICE_WORDS, PAID_NOTICE_WORDS_EN, 'отправил деньги продавцу', 'вернул деньги покупателю', 'написал отзыв к заказу', 'администратор')
def is_funpay_notice(author_id: Any, author_name: str, content: str) -> bool:
    a_low = (author_name or '').lower()
    if str(author_id) == '0':
        return True
    else:
        if author_id not in (None, ''):
            return False
        else:
            if 'оповещение' in a_low or 'служба поддержки' in a_low:
                return True
            else:
                if _FUNPAY_NOTICE.match(content or ''):
                    return True
                else:
                    c_low = (content or '').lower()
                    return any((w in c_low for w in _NOTICE_WORDS))
MONTHS_RU = {'января': 1, 'январь': 1, 'янв': 1, 'февраля': 2, 'февраль': 2, 'февр': 2, 'фев': 2, 'марта': 3, 'март': 3, 'мар': 3, 'апреля': 4, 'апрель': 4, 'апр': 4, 'мая': 5, 'май': 5, 'июня': 6, 'июнь': 6, 'июн': 6, 'июля': 7, 'июль': 7, 'июл': 7, 'августа': 8, 'август': 8, 'авг': 8, 'сентября': 9, 'сентябрь': 9, 'сент': 9, 'сен': 9, 'октября': 10, 'октябрь': 10, 'окт': 10, 'ноября': 11, 'ноябрь': 11, 'ноя': 11, 'декабря': 12, 'декабрь': 12, 'дек': 12}
_FUNPAY_DEFAULT_SENTINEL = object()
_EN_DATE_WORDS = {'just now': 'только что', 'today': 'сегодня', 'yesterday': 'вчера', 'january': 'января', 'february': 'февраля', 'march': 'марта', 'april': 'апреля', 'may': 'мая', 'june': 'июня', 'july': 'июля', 'august': 'августа', 'september': 'сентября', 'october': 'октября', 'november': 'ноября', 'december': 'декабря', 'jan': 'янв', 'feb': 'фев', 'mar': 'мар', 'apr': 'апр', 'jun': 'июн', 'jul': 'июл', 'aug': 'авг', 'sep': 'сен', 'sept': 'сен', 'oct': 'окт', 'nov': 'ноя', 'dec': 'дек'}
_EN_DATE_RE = re.compile('\\b(' + '|'.join(sorted(_EN_DATE_WORDS, key=len, reverse=True)) + ')\\b\\.?')
def parse_funpay_date(date_str: Optional[str], default_dt: Any=_FUNPAY_DEFAULT_SENTINEL) -> Any:
    msk_tz = timezone(timedelta(hours=3))
    now_utc = datetime.now(timezone.utc)
    now_msk = datetime.now(msk_tz)
    fallback = now_utc if default_dt is _FUNPAY_DEFAULT_SENTINEL else default_dt
    if not date_str:
        return fallback
    else:
        raw_s = str(date_str).lower().strip()
        s = re.sub('\\b([а-яё]+)\\.', '\\1', raw_s).replace(' в ', ', ').replace('  ', ' ')
        s = _EN_DATE_RE.sub(lambda m: _EN_DATE_WORDS[m.group(1)], s)
        if 'только что' in s:
            return now_utc
        else:
            m_min = re.search('(\\d+)\\s*(?:мин|минут|minute)', s)
            if m_min:
                mins = int(m_min.group(1))
                return now_utc - timedelta(minutes=mins)
            else:
                m_hr = re.search('(\\d+)\\s*(?:час|часа|часов|hour)', s)
                if m_hr:
                    hrs = int(m_hr.group(1))
                    return now_utc - timedelta(hours=hrs)
                else:
                    if 'сегодня' in s:
                        time_match = re.search('(\\d{1,2}):(\\d{2})(?::(\\d{2}))?', s)
                        if time_match:
                            h, m = (int(time_match.group(1)), int(time_match.group(2)))
                            sec = int(time_match.group(3)) if time_match.group(3) else 0
                            dt_msk = now_msk.replace(hour=h, minute=m, second=sec, microsecond=0)
                            return dt_msk.astimezone(timezone.utc)
                        else:
                            return now_utc
                    else:
                        if 'вчера' in s:
                            time_match = re.search('(\\d{1,2}):(\\d{2})(?::(\\d{2}))?', s)
                            yesterday_msk = now_msk - timedelta(days=1)
                            if time_match:
                                h, m = (int(time_match.group(1)), int(time_match.group(2)))
                                sec = int(time_match.group(3)) if time_match.group(3) else 0
                                dt_msk = yesterday_msk.replace(hour=h, minute=m, second=sec, microsecond=0)
                                return dt_msk.astimezone(timezone.utc)
                            else:
                                return yesterday_msk.astimezone(timezone.utc)
                        else:
                            m_word = re.search('(\\d{1,2})\\s+([а-яё]+)(?:\\s+(\\d{2,4}))?(?:\\s*г\\.?)?.*?[,\\s]+(\\d{1,2}):(\\d{2})(?::(\\d{2}))?', s)
                            if m_word:
                                day = int(m_word.group(1))
                                month_name = m_word.group(2)
                                year_str = m_word.group(3)
                                hour = int(m_word.group(4))
                                minute = int(m_word.group(5))
                                sec = int(m_word.group(6)) if m_word.group(6) else 0
                                month = MONTHS_RU.get(month_name, 1)
                                if year_str:
                                    y_val = int(year_str)
                                    year = 2000 + y_val if y_val < 100 else y_val
                                else:
                                    year = now_msk.year
                                try:
                                    dt_msk = datetime(year, month, day, hour, minute, sec, tzinfo=msk_tz)
                                    if not year_str and dt_msk > now_msk:
                                            dt_msk = dt_msk.replace(year=dt_msk.year - 1)
                                    return dt_msk.astimezone(timezone.utc)
                                except Exception:
                                    pass
                                else:
                                    pass
                            m_date_only = re.search('^(\\d{1,2})\\s+([а-яё]+)(?:\\s+(\\d{2,4}))?(?:\\s*г\\.?)?$', s)
                            if m_date_only:
                                day = int(m_date_only.group(1))
                                month_name = m_date_only.group(2)
                                year_str = m_date_only.group(3)
                                month = MONTHS_RU.get(month_name, 1)
                                if year_str:
                                    y_val = int(year_str)
                                    year = 2000 + y_val if y_val < 100 else y_val
                                else:
                                    year = now_msk.year
                                try:
                                    dt_msk = datetime(year, month, day, 12, 0, 0, tzinfo=msk_tz)
                                    if not year_str and dt_msk > now_msk:
                                            dt_msk = dt_msk.replace(year=dt_msk.year - 1)
                                    return dt_msk.astimezone(timezone.utc)
                                except Exception:
                                    pass
                                else:
                                    pass
                            m_dmy = re.search('(\\d{1,2})\\.(\\d{1,2})\\.(\\d{2,4})(?:[,\\s]+(\\d{1,2}):(\\d{2})(?::(\\d{2}))?)?', s)
                            if m_dmy:
                                day = int(m_dmy.group(1))
                                month = int(m_dmy.group(2))
                                y_raw = int(m_dmy.group(3))
                                year = 2000 + y_raw if y_raw < 100 else y_raw
                                hour = int(m_dmy.group(4)) if m_dmy.group(4) else 12
                                minute = int(m_dmy.group(5)) if m_dmy.group(5) else 0
                                sec = int(m_dmy.group(6)) if m_dmy.group(6) else 0
                                try:
                                    dt_msk = datetime(year, month, day, hour, minute, sec, tzinfo=msk_tz)
                                    if dt_msk > now_msk:
                                        dt_msk = dt_msk.replace(year=dt_msk.year - 1)
                                    return dt_msk.astimezone(timezone.utc)
                                except Exception:
                                    pass
                                else:
                                    pass
                            m_dm = re.search('^(\\d{1,2})\\.(\\d{1,2})$', s)
                            if m_dm:
                                day = int(m_dm.group(1))
                                month = int(m_dm.group(2))
                                year = now_msk.year
                                try:
                                    dt_msk = datetime(year, month, day, 12, 0, 0, tzinfo=msk_tz)
                                    if dt_msk > now_msk:
                                        dt_msk = dt_msk.replace(year=dt_msk.year - 1)
                                    return dt_msk.astimezone(timezone.utc)
                                except Exception:
                                    pass
                                else:
                                    pass
                            m_time = re.search('^(\\d{1,2}):(\\d{2})(?::(\\d{2}))?$', s)
                            if m_time:
                                h = int(m_time.group(1))
                                m = int(m_time.group(2))
                                sec = int(m_time.group(3)) if m_time.group(3) else 0
                                dt_msk = now_msk.replace(hour=h, minute=m, second=sec, microsecond=0)
                                if dt_msk > now_msk + timedelta(minutes=1):
                                    dt_msk -= timedelta(days=1)
                                return dt_msk.astimezone(timezone.utc)
                            else:
                                try:
                                    dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                                    res = dt if dt.tzinfo else dt.replace(tzinfo=msk_tz)
                                    res_utc = res.astimezone(timezone.utc)
                                    if res_utc > now_utc:
                                        res_utc = now_utc
                                    return res_utc
                                except Exception:
                                    return fallback