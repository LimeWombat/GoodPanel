# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_own_lot.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from app.connectors.digiseller_client import PLATI_OWNER
from app.core.config import settings
from app.core.i18n import tr
from app.core.search_text import Matcher, fold
from app.services import plati_cataloguer as pc
from app.services import plati_form
logger = logging.getLogger(__name__)
TITLE_MAX = 80
SEARCH_LIMIT = 40
COVER_MAX_BYTES = 10485760
ROOT_TITLES = {33177: 'Игры', 138515: 'Подарочные карты', 33111: 'Сервисы'}
_MARKS = re.compile('[™®©]')
def clean_title(title: str) -> str:
    return re.sub('\\s+', ' ', _MARKS.sub('', title or '')).strip()
def title_problem(title: str) -> Optional[str]:
    text = clean_title(title)
    if not text:
        return tr('Напишите название лота')
    else:
        if len(text) > TITLE_MAX:
            return tr('На Plati название не длиннее {TITLE_MAX} символов (сейчас {count}): длиннее Plati обрежет', TITLE_MAX=TITLE_MAX, count=len(text))
        else:
            return None
def form_problem() -> Optional[str]:
    if not plati_form.public_base_url():
        if settings.EDITION == 'windows':
            return tr('Сервер Sellerist ещё не выдал этому ПК адрес для Plati: нужен интернет и активная подписка — «Настройки → Подписка → Проверить сейчас»')
        else:
            return tr('У панели не задан публичный адрес (PUBLIC_URL): Plati некуда спросить, что выдать покупателю')
    else:
        if not plati_form.endpoint_token('form'):
            return tr('На сервере не задан WEBHOOK_SHARED_SECRET: адрес выдачи для Plati не создан')
        else:
            return None
def _rank_folded(variants: List[str], name_f: str) -> int:
    if not name_f:
        return 3
    else:
        if name_f in variants:
            return 0
        else:
            if any((name_f.startswith(v) for v in variants)):
                return 1
            else:
                if any((f' {v}' in f' {name_f}' for v in variants)):
                    return 2
                else:
                    return 3
def search_pages(rows: List[Dict[str, Any]], query: str, limit: int=SEARCH_LIMIT) -> List[Dict[str, Any]]:
    q = (query or '').strip()
    if len(fold(q).replace(' ', '')) < 2:
        return []
    else:
        match = Matcher(q)
        variants = [' '.join(words) for words in match.variants]
        path_cache = {}
        found = []
        for row in rows:
            ru = str(row.get('name_ru') or '')
            en = str(row.get('name_en') or '')
            root = int(row.get('root') or 0)
            default_ru, default_en = pc.ROOT_DEFAULT_NAMES.get(root, ('', ''))
            raw_ru = [str(x) for x in row.get('path_ru') or [] if x] or ([default_ru] if default_ru else [])
            raw_en = [str(x) for x in row.get('path_en') or [] if x] or ([default_en] if default_en else [])
            pkey = (tuple(raw_ru), tuple(raw_en))
            cached_path = path_cache.get(pkey)
            if cached_path is None:
                segs_f = []
                seen_seg = set()
                for seg in (*raw_ru, *raw_en):
                    sf = fold(seg)
                    if sf and sf not in seen_seg:
                            seen_seg.add(sf)
                            segs_f.append(sf)
                cached_path = (segs_f, ' '.join(segs_f))
                path_cache[pkey] = cached_path
            segs_f, path_hay = cached_path
            ru_f = fold(ru) if ru else ''
            en_f = ru_f if en == ru else fold(en) if en else ''
            name_hay = ru_f if not en_f or en_f == ru_f else f'{ru_f} {en_f}' if ru_f else en_f
            full_hay = f'{name_hay} {path_hay}'.strip() if name_hay and path_hay else name_hay or path_hay
            if not full_hay or not match.in_hay(full_hay):
                continue
            else:
                if name_hay and match.in_hay(name_hay):
                    tier = 0
                    r = min(_rank_folded(variants, ru_f) if ru_f else 3, _rank_folded(variants, en_f) if en_f else 3)
                else:
                    tier = 1
                    r = min((_rank_folded(variants, sf) for sf in segs_f), default=3)
                found.append((tier, r, len(ru or en), row, raw_ru, raw_en))
        found.sort(key=lambda t: (t[0], t[1], t[2]))
        out = []
        for _, _, _, row, path_ru, path_en in found[:limit]:
            root = int(row.get('root') or 0)
            out.append({'category_id': int(row['category_id']), 'name_ru': row.get('name_ru') or row.get('name_en') or '', 'name_en': row.get('name_en') or '', 'root': ROOT_TITLES.get(root, ''), 'path': path_ru, 'path_en': path_en, 'commission': row.get('commission')})
        return out
def _name(item: Dict[str, Any]) -> str:
    return pc._locale(item.get('name'), 'ru-RU') or pc._locale(item.get('name'), 'en-US')
def attributes_view(attrs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # ***<module>.attributes_view: Failure: Different control flow
    out = []
    for attr in attrs or []:
        if not isinstance(attr, dict) or not attr.get('attribute_id'):
            continue
        else:
            values = [{'id': int(v['attribute_value_id']), 'name': _name(v)} for v in attr.get('values') or []]
            if values:
                out.append({'attribute_id': int(attr['attribute_id']), 'name': _name(attr) or tr('Атрибут {attribute_id}', attribute_id=attr['attribute_id']), 'required': bool(attr.get('is_necessary')), 'values': values})
    return out
async def search_pages_async(rows: List[Dict[str, Any]], query: str, limit: int=SEARCH_LIMIT) -> List[Dict[str, Any]]:
    return await asyncio.to_thread(search_pages, rows, query, limit)
async def wizard_info() -> Dict[str, Any]:
    from app.services import plati_catalogue_sync
    def _meta() -> Tuple[bool, Optional[float], Optional[float]]:
        rows = pc.load_catalogue()
        return (bool(rows), pc.catalogue_fetched_at(), plati_catalogue_sync.catalogue_age())
    ready, fetched_at, age = await asyncio.to_thread(_meta)
    plati_catalogue_sync.ensure_fresh(age=age)
    return {'form_problem': form_problem(), 'auto_fulfill_problem': auto_fulfill_problem(), 'catalogue_ready': ready, 'catalogue_fetched_at': fetched_at, 'catalogue': plati_catalogue_sync.status(), 'title_max': TITLE_MAX}
async def categories_payload(query: str) -> Dict[str, Any]:
    rows, fetched_at = await asyncio.to_thread(lambda: (pc.load_catalogue(), pc.catalogue_fetched_at()))
    return {'categories': await search_pages_async(rows, query), 'catalogue_ready': bool(rows), 'catalogue_fetched_at': fetched_at}
def pick_attributes(attrs: List[Dict[str, Any]], chosen: Dict[str, Any]) -> Tuple[Optional[List[Dict[str, int]]], Optional[str]]:
    picked = []
    wanted = {str(k): str(v) for k, v in (chosen or {}).items() if str(v or '').strip()}
    for attr in attributes_view(attrs):
        aid = str(attr['attribute_id'])
        value = wanted.pop(aid, None)
        if value is None:
            if attr['required']:
                return (None, tr('Заполните поле «{name}» — без него Plati не примет товар', name=attr['name']))
            else:
                continue
        else:
            if value not in {str(v['id']) for v in attr['values']}:
                return (None, tr('В поле «{name}» выбрано значение, которого нет у этой страницы Plati', name=attr['name']))
            else:
                picked.append({'attribute_id': int(aid), 'attribute_value_id': int(value)})
    if wanted:
        return (None, tr('Выбраны поля, которых нет у этой страницы Plati — выберите категорию заново'))
    else:
        return (picked, None)
async def cover_jpeg(image_url: Optional[str]) -> Tuple[Optional[bytes], Optional[str]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.cover_jpeg: Failure: Compilation Error
    src = (image_url or '').strip()
    if not src:
        return (None, None)
    from app.connectors.ggsel_client import GGselClient
    raw = GGselClient._resolve_local_image_bytes(src)
    if raw is None and src.startswith(('http://', 'https://')):
        from app.core.shared_transport import get_shared_client
            res = await get_shared_client().get(src, timeout=15.0, headers={'Accept': 'image/*'})
                if res.status_code != 200 or len(res.content) < 100:
                    return (None, tr('картинка по ссылке не скачалась (HTTP {status_code})', status_code=res.status_code))
                else:
                    if len(res.content) > COVER_MAX_BYTES:
                        return (None, tr('картинка больше 10 МБ'))
                    else:
                        raw = res.content
                    if raw is None:
                        return (None, tr('файл обложки не найден'))
                    else:
                        try:
                            return (await asyncio.to_thread(GGselClient._process_image_to_jpeg_bytes, raw), None)
                        except Exception:
                            return (None, tr('это не картинка или её формат не читается'))
                except Exception as e:
                        return (None, tr('картинка по ссылке не скачалась ({type_name})', type_name=type(e).__name__))
def _loc(ru: str, en: str) -> List[Dict[str, str]]:
    return [{'locale': 'ru-RU', 'value': ru}, {'locale': 'en-US', 'value': en}]
def create_payload(*, title: str, description: str, title_en: str, description_en: str, price: float, category_id: int, attributes: List[Dict[str, int]]) -> Dict[str, Any]:
    return {'content_type': 'form', 'name': _loc(clean_title(title), title_en), 'price': {'price': round(float(price), 2), 'currency': 'RUB'}, 'affiliate_program': 2, 'categories': [{'owner': PLATI_OWNER, 'cataloguer_category_id': int(category_id), 'cataloguer_attributes': attributes}], 'description': _loc(description.strip() or clean_title(title), description_en), 'guarantee': {'enabled': False, 'value': 0}, 'bonus': {'enabled': False, 'percent': 0}, 'pay_as_you_want': False, 'address_required': False, 'enabled': False}
async def create(client: Any, *, title: str, description: str, title_en: str, description_en: str, price: float, category_id: int, attributes: List[Dict[str, int]], image_url: Optional[str], active: bool) -> Dict[str, Any]:
    warnings = []
    pid, err = await client.create_arbitrary(create_payload(title=title, description=description, title_en=title_en, description_en=description_en, price=price, category_id=category_id, attributes=attributes))
    if not pid:
        return {'lot_id': None, 'error': err or tr('Plati не вернул номер товара'), 'warnings': [], 'active': False}
    else:
        res = await client.update_form_content(pid, plati_form.form_url(), options=False)
        if not client._ok(res):
            warnings.append(tr('Выдача не настроена ({value}): товар оставлен выключенным, иначе покупатель ничего не получит после оплаты', value=client.error_text(res)))
            return {'lot_id': str(pid), 'error': None, 'warnings': warnings, 'active': False}
        else:
            image, why = await cover_jpeg(image_url)
            if why:
                warnings.append(tr('Обложка не загружена: {why}', why=why))
            else:
                if image is not None and (not await client.upload_preview(pid, image)):
                        warnings.append(tr('Обложка не загружена: Plati её не принял'))
            on = False
            if active:
                on = await client.set_products_status([pid], True)
                if not on:
                    warnings.append(tr('Plati не включил товар: включите его в «Лотах»'))
            return {'lot_id': str(pid), 'error': None, 'warnings': warnings, 'active': on}
def auto_fulfill_problem() -> Optional[str]:
    if settings.PLATI_AUTO_FULFILL:
        return
    else:
        return tr('Автовыдача Plati выключена (Настройки → Правила): пока она выключена, заказы придут вам на ручную выдачу')