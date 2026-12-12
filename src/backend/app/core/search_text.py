# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/search_text.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
_LOOKALIKE = dict(zip((1072, 1074, 1077, 1082, 1084, 1085, 1086, 1088, 1089, 1090, 1091, 1093), 'abekmhopctyx', strict=True))
_SIGNS = {8482: 32, 174: 32, 169: 32}
_YO = {1105: 1077, 8217: None}
ALIAS_GROUPS: Tuple[Tuple[str, ...], ...] = tuple((tuple(g) for g in json.loads((Path(__file__).parent / 'search_aliases.json').read_text(encoding='utf-8'))))
def _fix_lookalikes(word: str) -> str:
    has_latin = any(('a' <= ch <= 'z' for ch in word))
    has_cyr = any((1072 <= ord(ch) <= 1103 or ord(ch) == 1105 for ch in word))
    if has_latin and has_cyr:
        return word.translate(_LOOKALIKE)
    else:
        return word
@lru_cache(maxsize=4096)
def fold(text: object) -> str:
    raw = '' if text is None else str(text)
    s = unicodedata.normalize('NFKC', raw.translate(_SIGNS)).casefold()
    s = s.translate(_YO).replace('\'', '')
    s = re.sub('[^\\w]|_', ' ', s)
    s = re.sub('(?<=[^\\W\\d_])(?=\\d)|(?<=\\d)(?=[^\\W\\d_])', ' ', s)
    return ' '.join((_fix_lookalikes(w) for w in s.split()))
def _alias_forms() -> List[Tuple[Tuple[str, ...], List[Tuple[str, ...]]]]:
    forms = []
    for group in ALIAS_GROUPS:
        folded = [tuple(fold(g).split()) for g in group]
        for i, src in enumerate(folded):
            forms.append((src, [d for j, d in enumerate(folded) if j != i]))
    return forms
_ALIASES = _alias_forms()
def query_variants(query: object) -> List[List[str]]:
    return [list(v) for v in _variants(str(query or ''))]
@lru_cache(maxsize=256)
def _variants(query: str) -> Tuple[Tuple[str, ...], ...]:
    base = fold(query).split()
    if not base:
        return ()
    else:
        out = [base]
        for src, others in _ALIASES:
            n = len(src)
            for i in range(len(base) - n + 1):
                if tuple(base[i:i + n]) == src:
                    for dst in others:
                        v = base[:i] + list(dst) + base[i + n:]
                        if v not in out:
                            out.append(v)
        return tuple((tuple(v) for v in out))
def _word_in(word: str, hay: str, words: Sequence[str]) -> bool:
    if len(word) >= 4:
        return word in hay
    else:
        if word.isdigit():
            return word in words
        else:
            return any((w.startswith(word) for w in words))
class Matcher:
    def __init__(self, query: object) -> None:
        self.variants = query_variants(query)
    def __bool__(self) -> bool:
        return bool(self.variants)
    def __call__(self, *fields: object) -> bool:
        return self.in_hay(' '.join((fold(f) for f in fields if f not in (None, ''))))
    def in_hay(self, hay: str) -> bool:
        if not self.variants:
            return True
        else:
            words = hay.split()
            compact = hay.replace(' ', '')
            for query_words in self.variants:
                if all((_word_in(w, hay, words) for w in query_words)):
                    return True
                else:
                    if len(''.join(query_words)) >= 6 and (not query_words[(-1)].isdigit()) and (''.join(query_words) in compact):
                                return True
            return False
def matches(query: object, *fields: object) -> bool:
    return Matcher(query)(*fields)
def rank(query: object, name: object) -> int:
    name_f = fold(name)
    variants = [' '.join(words) for words in query_variants(query)]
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
class SearchIndex:
    def __init__(self, items: List[Any], text_of: Callable[[Any], Sequence[object]]) -> None:
        self.items = items
        self.names = []
        self.hays = []
        for it in items:
            fields = [fold(f) for f in text_of(it) if f not in [None, '']]
            self.names.append(fields[0] if fields else '')
            self.hays.append(' '.join(fields))
    def find(self, query: object, limit: Optional[int]=None) -> List[Any]:
        m = Matcher(query)
        if not m:
            return list(self.items)
        else:
            variants = [' '.join(words) for words in m.variants]
            found = []
            for i, hay in enumerate(self.hays):
                if not m.in_hay(hay):
                    continue
                else:
                    name = self.names[i]
                    r = 0 if name in variants else 1 if any((name.startswith(v) for v in variants)) else 2 if any((f' {v}' in f' {name}' for v in variants)) else 3
                    found.append((r, i))
            found.sort()
            out = [self.items[i] for _, i in found]
            return out[:limit] if limit else out
def filter_ranked(query: object, items: List[Any], text_of: Callable[[Any], Sequence[object]]) -> List[Any]:
    return SearchIndex(items, text_of).find(query)
_INDEX_CACHE: Dict[str, Tuple[List[Any], SearchIndex]] = {}
pass
async def ranked_cached(key: str, query: object, items: List[Any], text_of: Callable[[Any], Sequence[object]], limit: Optional[int]) -> List[Any]:
    cached = _INDEX_CACHE.get(key)
    if cached is not None and cached[0] is items:
        index = cached[1]
    else:
        index = await asyncio.to_thread(SearchIndex, items, text_of)
        if len(_INDEX_CACHE) >= 16 and key not in _INDEX_CACHE:
                _INDEX_CACHE.pop(next(iter(_INDEX_CACHE)), None)
        _INDEX_CACHE[key] = (items, index)
    return await asyncio.to_thread(index.find, query, limit)
def _matched_indices_sync(query: object, texts: Sequence[str]) -> List[int]:
    match = Matcher(query)
    if not match:
        return list(range(len(texts)))
    else:
        return [i for i, t in enumerate(texts) if match(t)]
async def matched_indices(query: object, texts: Sequence[str]) -> List[int]:
    return await asyncio.to_thread(_matched_indices_sync, query, texts)
def remote_queries(query: object, limit: int=4) -> List[str]:
    raw = str(query or '').strip()
    out = [raw] if raw else []
    for words in query_variants(raw):
        text = ' '.join(words)
        if text not in (o.casefold() for o in out):
            if text not in out:
                out.append(text)
    return out[:limit]