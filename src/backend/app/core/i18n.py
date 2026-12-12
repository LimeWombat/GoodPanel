# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/i18n.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _owner_lang
import contextlib
import contextvars
from typing import Callable, Generic, Iterator, TypeVar
from app.core.config import settings
from app.i18n_en import EN
T = TypeVar('T')
DEFAULT_LANG = 'ru'
KNOWN_LANGS = ('ru', 'en')
current_lang: contextvars.ContextVar[str] = contextvars.ContextVar('ui_lang', default='')
_owner_lang: str = DEFAULT_LANG
def allowed_languages() -> list[str]:
    wanted = [x.strip().lower() for x in str(settings.UI_LANGUAGES or '').split(',')]
    allowed = [x for x in KNOWN_LANGS if x in wanted]
    return allowed or [DEFAULT_LANG]
def normalize(lang: object) -> str:
    value = str(lang or '').strip().lower()[:2]
    return value if value in allowed_languages() else DEFAULT_LANG
def effective_lang() -> str:
    return current_lang.get() or owner_lang()
def tr(ru: str, **values: object) -> str:
    text = EN.get(ru) or ru if effective_lang() == 'en' else ru
    if not values:
        return text
    else:
        try:
            return text.format_map(values)
        except (KeyError, IndexError, ValueError):
            return text
def tr_key(ru: str) -> str:
    return ru
def tr_in(fragment: str, text: object) -> bool:
    value = str(text or '')
    return fragment in value or (EN.get(fragment) or '\x00') in value
def tr_is(fragment: str, text: object) -> bool:
    value = str(text or '')
    return value == fragment or value == (EN.get(fragment) or '\x00')
def tr_forms(ru: str, **values: object) -> tuple[str, ...]:
    forms = [ru, EN.get(ru) or ru]
    if values:
        forms = [f.format_map(values) for f in forms]
    return tuple(dict.fromkeys(forms))
def tr_startswith(fragment: str, text: object) -> bool:
    value = str(text or '')
    return value.startswith(fragment) or value.startswith(EN.get(fragment) or '\x00')
@contextlib.contextmanager
def use_lang(lang: object) -> Iterator[None]:
    token = current_lang.set(normalize(lang))
    try:
        yield
    finally:
        current_lang.reset(token)
def owner_lang() -> str:
    return normalize(_owner_lang)
def set_owner_lang(lang: object) -> None:
    global _owner_lang
    _owner_lang = str(lang or DEFAULT_LANG).strip().lower()[:2]
async def load_owner_lang() -> str:
    from sqlalchemy import select
    from app.db.session import async_session_factory
    from app.models.user import User
    async with async_session_factory() as session:
        row = (await session.execute(select(User.ui_language).order_by(User.is_superuser.desc(), User.id).limit(1))).first()
    set_owner_lang(row[0] if row else DEFAULT_LANG)
    return owner_lang()
class owner_text(Generic[T]):
    def __init__(self, fn: Callable[[], T]) -> None:
        self.fn = fn
    def __get__(self, obj: object, owner: type | None=None) -> T:
        with use_lang(owner_lang()):
            return self.fn()