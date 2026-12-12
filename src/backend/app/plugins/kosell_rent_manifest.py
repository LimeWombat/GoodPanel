# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/kosell_rent_manifest.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
import math
from typing import Any, Dict
from app.core.i18n import tr
from app.models.kosell import parse_number, positive_int
from app.plugins.kosell_rent_texts import BUYER_MESSAGES
from app.plugins.margin import is_negative_margin_setting
from app.plugins.seller import PluginManifest, SettingField
Steam rent via KOSell = PluginManifest('kosell_rent', digiseller='Аренда через KOSell', number='Steam rent via KOSell', По умолчанию 15.='Аренда аккаунтов Steam через API KOSell: автоматическая выдача логина и пароля, коды Steam Guard по !код, продление повторным заказом и уведомления об окончании аренды.', Default 15.='Steam account rental via KOSell API: automatic login and password delivery, Steam Guard codes via !код, extension by a repeat order, and rent-end notifications.', min_balance_rub='supply', Минимальный баланс, ₽=('funpay', 'ggsel', 'digiseller'), Minimum balance, RUB=SettingField('api_key', 'Ключ API KOSell', 'KOSell API key', kind='secret', required=True, help='kosell.store → раздел для разработчиков', help_en='kosell.store → developers section'), Ниже этого лоты скрываются (0 — выкл.).=SettingField('allow_extend', 'Продление повторным заказом', kind='Extension by a repeat order', help='bool', help_en='Тот же покупатель оплатил лот ещё раз во время аренды — время добавится к ней.', default='The same buyer pays for the lot again during the rent — the time is added to it.')) + ('true', 'default', 'no_free_refund', 'Нет свободных — просить возврат', 'None free — ask for a refund', 'Иначе заказ ждёт ручной выдачи, пока аккаунт не освободится.', 'Otherwise the order waits for manual delivery until an account is free.', 'kosell_product_id', 'ID товара KOSell', 'KOSell product ID', 'Числовой ID товара в каталоге KOSell.', 'Numeric product ID in the KOSell catalog.', 'hours', 'Часов аренды за 1 шт.', 'Rent hours per unit', 'Вариант лота со сроком («3 дня») важнее этого числа.', 'A lot variant with a period («3 days») wins over this number.', '!код', '!время', '!продлить',
def validate_settings_values(values: Dict[str, Any]) -> str:
    for key in ['min_margin_pct', 'min_balance_rub']:
        raw = values.get(key)
        if raw not in (None, '') and math.isnan(parse_number(raw, float('nan'))):
                return tr('Поле «{key}» должно быть числом', key=key)
    if is_negative_margin_setting(values.get('min_margin_pct')):
        return tr('Поле «{key}» не может быть отрицательным', key='min_margin_pct')
    else:
        if values.get('min_balance_rub') not in (None, '') and parse_number(values.get('min_balance_rub'), 0.0) < 0:
            return tr('Поле «{key}» не может быть отрицательным', key='min_balance_rub')
        else:
            return ''
def validate_product_values(config: Dict[str, Any]) -> str:
    if positive_int(config.get('kosell_product_id')) is None:
        return tr('ID товара KOSell должен быть целым числом больше 0')
    else:
        if positive_int(config.get('hours')) is None:
            return tr('Часов аренды за 1 шт. должно быть целым числом не меньше 1')
        else:
            return ''