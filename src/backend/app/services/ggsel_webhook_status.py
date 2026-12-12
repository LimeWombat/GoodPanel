# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_webhook_status.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import time
from typing import Any, Dict, Iterable, Optional, Tuple
from app.core.i18n import tr
from app.services import ggsel_chat_poll
def coverage(account_ids: Iterable[int], by_account: Dict[int, float], now: Optional[float]=None) -> Tuple[int, int]:
    ids = list(account_ids)
    current = time.time() if now is None else now
    covered = sum((1 for i in ids if by_account.get(i) is not None and current - by_account[i] < ggsel_chat_poll.WEBHOOK_ACTIVE_WINDOW_SECONDS))
    return (covered, len(ids))
pass
def fastest_poll_interval(account_ids: Iterable[int], by_account: Dict[int, float], now: Optional[float]) -> float:
    ids = list(account_ids)
    if not ids:
        return ggsel_chat_poll.POLL_NO_WEBHOOK_SECONDS
    else:
        return min((ggsel_chat_poll.effective_poll_interval(by_account.get(i), now) for i in ids))
# return (None,)
def health_note(account_ids: Iterable[int], hooks: Dict[str, Any], by_account: Dict[int, float], now: Optional[float]) -> Optional[str]:
    ids = list(account_ids)
    if not ids:
        return
    else:
        last = hooks['last_at']
        if last is None:
            return tr('Вебхук сообщений GGSel с запуска панели не приходил: новые сообщения GGSel приходят опросом раз в 30 сек. Чтобы они приходили сразу, укажите в кабинете GGSel адрес /api/v1/webhooks/ggsel/debate-message вашей панели')
        else:
            covered, total = coverage(ids, by_account, now)
            if covered < total:
                return tr('Вебхук сообщений GGSel приходит у {covered} из {total} аккаунтов; у остальных новые сообщения приходят опросом раз в 30 сек. Укажите адрес /api/v1/webhooks/ggsel/debate-message в кабинете GGSel каждого аккаунта', covered=covered, total=total)
            else:
                minutes = int(((time.time() if now is None else now) - last) // 60)
                ago = tr('только что') if minutes < 1 else tr('{minutes} мин назад', minutes=minutes)
                return tr('Вебхук сообщений GGSel работает: последний {ago}, всего с запуска {count}', ago=ago, count=hooks['count'])