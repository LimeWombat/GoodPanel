# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/market_link.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from app.core.config import settings
from app.services.catalog_demand_view import norm
logger = logging.getLogger(__name__)
OVERRIDES_FILE = os.path.join(settings.DATA_DIR, 'market_slug_overrides.json')
GAME_ROOT = 'igry-po-nazvaniyu'
CURRENCY_ROOTS = ('game-currency', 'mobile-games')
CURRENCY_WORDS = ('валют', 'донат', 'top-up', 'топ-ап', 'гем', 'монет', 'кристалл', 'облигаци', 'монохром', 'пополнени')
def link_norm(text: str) -> str:
    return norm(re.sub('[’\'`´]', '', text or ''))
def game_name(full_title: str) -> Optional[str]:
    parts = [p.strip() for p in (full_title or '').split('>')]
    return parts[1] if len(parts) >= 2 and parts[1] else None
def load_overrides(path: str=OVERRIDES_FILE) -> Dict[str, Optional[str]]:
    try:
        with open(path, encoding='utf-8') as f:
            raw = (json.load(f) or {}).get('overrides') or {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        logger.warning('market_slug_overrides.json not read: %s', e)
        return {}
    return {link_norm(k): str(v) if v else None for k, v in raw.items() if not str(k).startswith('_')}
@dataclass
class TrackerIndex:
    by_title: Dict[str, List[Tuple[str, str]]]
    slugs: set[str]
    overrides: Dict[str, Optional[str]]
    def resolve(self, full_title: str) -> Optional[Tuple[str, str]]:
        # ***<module>.TrackerIndex.resolve: Failure: Different control flow
        name = game_name(full_title)
        if not name:
            return
        else:
            key = link_norm(name)
            if key in self.overrides:
                slug = self.overrides[key]
                return (slug, 'override') if slug and slug in self.slugs else None
            else:
                found = self.by_title.get(key, [])
                if len(found) == 1:
                    return (found[0][0], 'title')
                else:
                    if len(found) > 1:
                        path = (full_title or '').lower()
                        wants_currency = any((w in path for w in CURRENCY_WORDS))
                        roots = CURRENCY_ROOTS if wants_currency else (GAME_ROOT,)
                        by_root = [s for s, root in found if root in roots]
                        if len(by_root) == 1:
                            return (by_root[0], 'root')
def build_index(categories: Iterable[Tuple[str, str, str]], overrides: Optional[Dict[str, Optional[str]]]=None) -> TrackerIndex:
    by_title = defaultdict(list)
    slugs = set()
    for slug, root, title in categories:
        by_title[link_norm(title)].append((slug, root))
        slugs.add(slug)
    return TrackerIndex(by_title, slugs, load_overrides() if overrides is None else overrides)
def link_report(ads_titles: Sequence[str], index: TrackerIndex) -> Dict[str, object]:
    games = {}
    for t in ads_titles:
        n = game_name(t)
        if n:
            games.setdefault(link_norm(n), t)
    linked, ambiguous, missing = (0, [], [])
    for key, sample in games.items():
        if index.resolve(sample):
            linked += 1
            continue
        else:
            if len(index.by_title.get(key, [])) > 1:
                ambiguous.append({'game': game_name(sample), 'slugs': [s for s, _ in index.by_title[key]]})
            else:
                missing.append(game_name(sample))
    return {'games': len(games), 'linked': linked, 'ambiguous': ambiguous, 'unlinked': sorted((m for m in missing if m))}