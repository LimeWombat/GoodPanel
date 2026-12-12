# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_conditions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from dataclasses import dataclass, field
from typing import Optional, Tuple
@dataclass(frozen=True)
class Conditions:
    ru: Tuple[str, ...] = ()
    en: Tuple[str, ...] = ()
    platform: Optional[str] = None
    region_tag_ru: Optional[str] = None
    region_tag_en: Optional[str] = None
    replacements_ru: Tuple[Tuple[str, str], ...] = ()
    replacements_en: Tuple[Tuple[str, str], ...] = ()
    exclusive: bool = field(default=False, compare=False)
    def __bool__(self) -> bool:
        return bool(self.ru or self.en or self.platform or self.region_tag_ru)
_HEADERS = {('ggsel', 'ru'): '⚠️ Особые условия:', ('ggsel', 'en'): '⚠️ Special conditions:', ('funpay', 'ru'): '⚠️ Особые условия:', ('funpay', 'en'): 'Special conditions:'}
_BEFORE_HEADERS = ('🚀', '⚙️', 'How to receive', '✅')
def merge_into_description(description: str, cond: Conditions, lang: str='ru', voice: str='ggsel') -> str:
    # ***<module>.merge_into_description: Failure: Different control flow
    text = description or ''
    pairs = cond.replacements_ru if lang == 'ru' else cond.replacements_en
    for old, new in pairs:
        text = text.replace(old, new)
    lines = cond.ru if lang == 'ru' else cond.en
    if lines and lines[0] in text:
        return text
    else:
        bullet = '• ' if voice == 'funpay' and lang == 'ru' else '- '
        block = '\n'.join([_HEADERS[voice, lang]] + [bullet + line for line in lines])
        parts = text.split('\n\n')
        for i, part in enumerate(parts):
            if part.lstrip().startswith(_BEFORE_HEADERS):
                parts.insert(i, block)
                return '\n\n'.join(parts)
        parts.insert(1 if len(parts) > 1 else len(parts), block)
        return '\n\n'.join(parts)