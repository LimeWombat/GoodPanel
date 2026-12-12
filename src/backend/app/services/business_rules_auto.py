# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/business_rules_auto.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from typing import Any, Dict, List
from app.core.config import settings
from app.core.i18n import tr_key
def _rule(key: str, kind: str, group: str, label: str, hint: str, default: Any, **kw: Any) -> Dict[str, Any]:
    return {'key': key, 'kind': kind, 'group': group, 'label': label, 'hint': hint, 'default': default, **kw}
AUTO_RULES: List[Dict[str, Any]] = [_rule('PLATI_PRICE_GUARD', 'bool', 'auto', tr_key('Plati: сразу поднимать цену ниже минимума'), tr_key('Цена товара ниже «Минимума для цены» поднимается до расчётной сразу, не дожидаясь вас.'), True, needs='plati+supplier'), _rule('PLATI_AUTO_REPRICE', 'bool', 'auto', tr_key('Plati: следовать за ценой поставщика'), tr_key('Любое изменение цены поставщика от 3 % переносится в цену товара. Выключено — только отчёт.'), False, needs='plati+supplier'), _rule('PLATI_AUTO_FULFILL', 'bool', 'auto', tr_key('Plati: выдавать заказы автоматически'), tr_key('Выключено — заказ ждёт ручной выдачи, вам приходит оповещение.'), False, needs='plati')]
def nova_balance_hide() -> bool:
    return bool(getattr(settings, 'NOVA_BALANCE_HIDE', True))