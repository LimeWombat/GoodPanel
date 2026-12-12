# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/spec.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
FUNPAY_META_TYPE = 'funpay_meta'
INPUT_NONE = ''
INPUT_STEAM_FRIEND_LINK = 'steam_friend_link'
INPUT_STEAM_LOGIN = 'steam_login'
INPUT_TG_USERNAME = 'tg_username'
INPUT_PLAYER_ID = 'player_id'
@dataclass
class FunPayLotSpec:
    key: str
    source_lot_id: int
    category: str
    node_id: int
    fields: Dict[str, str]
    summary_ru: str
    summary_en: str
    desc_ru: str
    desc_en: str
    payment_msg_ru: str
    payment_msg_en: str
    price: float
    wholesale_rub: float
    game_name: str
    image_url: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    @property
    def title(self) -> str:
        return self.summary_ru or self.meta.get('display_title') or self.game_name
    def custom_options_json(self) -> str:
        return json.dumps([{'type': FUNPAY_META_TYPE, 'key': self.key, **self.meta}], ensure_ascii=False)
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
def read_funpay_meta(custom_options: Optional[str]) -> Optional[Dict[str, Any]]:
    if not custom_options:
        return
    else:
        try:
            data = json.loads(custom_options)
        except (TypeError, ValueError):
            return None
        items = data if isinstance(data, list) else [data]
        for it in items:
            if isinstance(it, dict) and it.get('type') == FUNPAY_META_TYPE:
                    return it
        return None