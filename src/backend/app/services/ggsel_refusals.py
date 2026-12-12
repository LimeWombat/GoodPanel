# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_refusals.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from app.core.i18n import tr, tr_key
PARENT_CATEGORY_MARK = 'дочерние категории'
BELOW_MIN_MARK = 'ниже минимальной цены'
PARENT_CATEGORY_NOTE = tr_key('GGSel разбил категорию оффера на подкатегории: цена не сохранится, пока оффер не перенесён в подкатегорию')
BELOW_MIN_NOTE = tr_key('GGSel не принимает цену ниже минимальной для категории: на GGSel осталась прежняя цена')
class GGselRefusal(Exception):
    note = PARENT_CATEGORY_NOTE
    def __init__(self, offer_id: str) -> None:
        super().__init__(offer_id)
        self.offer_id = offer_id
    def reason(self) -> str:
        return tr(self.note)
    def __str__(self) -> str:
        return f'GGSel {self.offer_id}: {self.reason()}'
class ParentCategory(GGselRefusal):
    note = PARENT_CATEGORY_NOTE
class BelowCategoryMin(GGselRefusal):
    note = BELOW_MIN_NOTE
def refusal_of(error: str, offer_id: str) -> Optional[GGselRefusal]:
    if PARENT_CATEGORY_MARK in error:
        return ParentCategory(offer_id)
    else:
        if BELOW_MIN_MARK in error:
            return BelowCategoryMin(offer_id)
        else:
            return None