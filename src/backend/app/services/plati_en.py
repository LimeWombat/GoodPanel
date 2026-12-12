# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_en.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, Optional, Tuple
from fastapi import HTTPException
from app.core.i18n import tr
from app.services.plati_own_lot import TITLE_MAX, clean_title, form_problem, title_problem
_CYRILLIC = re.compile('[Ѐ-ӿ]')
def en_texts(title_en: Optional[str], description_en: Optional[str], description_ru: str) -> Tuple[str, str]:
    title = clean_title(title_en or '')
    return (title, (description_en or '').strip() or (title if not description_ru.strip() else ''))
def en_kwargs(lot: Any, description: str) -> Dict[str, str]:
    title, text = en_texts(lot.title_en, lot.description_en, description)
    return {'title_en': title, 'description_en': text}
def en_problem(title: str, description: str, title_en: Optional[str], description_en: Optional[str]) -> Optional[str]:
    name, text = en_texts(title_en, description_en, description)
    if not name:
        return tr('Впишите название на английском: Plati требует его для английской версии лота')
    else:
        if clean_title(title) == name and _CYRILLIC.search(name):
            return tr('Английское название совпадает с русским: впишите его по-английски')
        else:
            if _CYRILLIC.search(name):
                return tr('В английском названии не должно быть русских букв')
            else:
                if len(name) > TITLE_MAX:
                    return tr('На Plati английское название не длиннее {TITLE_MAX} символов (сейчас {count}): длиннее Plati обрежет', TITLE_MAX=TITLE_MAX, count=len(name))
                else:
                    if not text:
                        return tr('Впишите описание на английском: Plati требует его для английской версии лота')
                    else:
                        if description.strip() == text and _CYRILLIC.search(text):
                            return tr('Английское описание совпадает с русским: впишите его по-английски')
                        else:
                            if _CYRILLIC.search(text):
                                return tr('В английском описании не должно быть русских букв')
                            else:
                                return None
def lot_problem(lot: Any, title: str, description: str) -> Optional[str]:
    problem = title_problem(title) or en_problem(title, description, lot.title_en, lot.description_en)
    if problem or (problem := form_problem()):
        return problem
    else:
        return None if lot.category_id else tr('Выберите страницу каталога Plati')
def require_category(lot: Any) -> int:
    if not lot.category_id:
        raise HTTPException(status_code=400, detail=tr('Выберите страницу каталога Plati'))
    else:
        return int(lot.category_id)