# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/category_search.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
from app.core.search_text import Matcher, rank, remote_queries
def funpay_nodes(all_nodes: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    match = Matcher(query)
    found = [n for n in all_nodes if match(n['title']) or query.strip() in str(n['node_id'])]
    return sorted(found, key=lambda n: rank(query, n['title']))[:100]
def funpay_games(games: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    match = Matcher(query)
    found = [g for g in games if match(g['title']) or any((match(g['title'], s['title']) for s in g.get('sections', [])))]
    return sorted(found, key=lambda g: rank(query, g['title']))
async def ggsel_categories(client: Any, query: str) -> List[Dict[str, Any]]:
    seen = set()
    merged = []
    for q in remote_queries(query):
        batch = await client.search_categories(q)
        if not batch:
            continue
        else:
            for cat in batch:
                cid = cat.get('id')
                if cid not in seen:
                    seen.add(cid)
                    merged.append(cat)
            return merged
    return merged