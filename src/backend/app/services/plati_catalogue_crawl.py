# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_catalogue_crawl.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _CACHE
import asyncio
import json
import threading
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple
import httpx
_CACHE_LOCK = threading.Lock()
_CACHE: Optional[Tuple[Tuple[str, int, int], List[Dict[str, Any]], Optional[float], int]] = None
def invalidate_cache() -> None:
    global _CACHE
    with _CACHE_LOCK:
        _CACHE = None
async def _fetch_page(pc: Any, client: Any, folder_id: int, page: int, req_count: List[int]) -> List[Dict[str, Any]]:
    retries = max(1, int(getattr(pc, 'PAGE_RETRIES', 3)))
    retry_pause = float(getattr(pc, 'RETRY_PAUSE_SECONDS', 2.0))
    for attempt in range(retries):
        if req_count[0] >= pc.MAX_REQUESTS:
            raise RuntimeError(f'cataloguer crawl exceeded max requests ({pc.MAX_REQUESTS})')
        else:
            if req_count[0] > 0:
                pause = retry_pause * attempt if attempt > 0 else pc.PAUSE_SECONDS
                if pause > 0:
                    await asyncio.sleep(pause)
            req_count[0] += 1
        try:
            batch = await client.cataloguer_categories(folder_id, page=page, count=pc.PAGE_SIZE)
        except httpx.HTTPError:
            if attempt + 1 >= retries:
                raise
        else:
            if isinstance(batch, list):
                return batch
            else:
                if attempt + 1 >= retries:
                    raise RuntimeError(f'cataloguer folder {folder_id} page {page}: no answer')
    raise RuntimeError(f'cataloguer folder {folder_id} page {page}: no answer')
async def crawl_root_bfs(pc: Any, client: Any, root_id: int, *, seen_pages: Optional[Set[int]]=None, all_roots: Optional[Set[int]]=None, budget: Optional[List[int]]=None) -> List[Dict[str, Any]]:
    seen = seen_pages if seen_pages is not None else set()
    roots_set = all_roots if all_roots is not None else set(pc.ROOTS)
    req_count = budget if budget is not None else [0]
    visited_folders = {root_id}
    queue = deque([(root_id, 0, (), ())])
    rows = []
    root_ru, root_en = pc.ROOT_DEFAULT_NAMES.get(root_id, ('', ''))
    while queue:
        folder_id, depth, rel_ru, rel_en = queue.popleft()
        if depth > pc.MAX_DEPTH:
            raise RuntimeError(f'cataloguer crawl exceeded max depth ({pc.MAX_DEPTH}) at category {folder_id}')
        page = 1
        while True:
            batch = await _fetch_page(pc, client, folder_id, page, req_count)
            for raw in batch:
                if not isinstance(raw, dict) or not raw.get('category_id'):
                    continue
                else:
                    cid = int(raw['category_id'])
                    name_ru = pc._locale(raw.get('name'), 'ru-RU')
                    name_en = pc._locale(raw.get('name'), 'en-US')
                    if raw.get('has_child_categories'):
                        if cid == root_id:
                            if name_ru:
                                root_ru = name_ru
                            if name_en:
                                root_en = name_en
                            continue
                        else:
                            if cid in roots_set or cid in visited_folders:
                                continue
                            else:
                                if depth + 1 > pc.MAX_DEPTH:
                                    raise RuntimeError(f'cataloguer crawl exceeded max depth ({pc.MAX_DEPTH}) at category {cid}')
                                else:
                                    visited_folders.add(cid)
                                    seg_ru, seg_en = (name_ru or name_en, name_en or name_ru)
                                    queue.append((cid, depth + 1, rel_ru + ((seg_ru,) if seg_ru else ()), rel_en + ((seg_en,) if seg_en else ())))
                    else:
                        if cid in seen:
                            continue
                        else:
                            seen.add(cid)
                            rows.append({'category_id': cid, 'name_ru': name_ru, 'name_en': name_en, 'commission': raw.get('commission_percent'), 'root': root_id, 'path_ru': list(rel_ru), 'path_en': list(rel_en)})
            if len(batch) < pc.PAGE_SIZE:
                break
            else:
                page += 1
    prefix_ru = [root_ru or root_en] if root_ru or root_en else []
    prefix_en = [root_en or root_ru] if root_ru or root_en else []
    for row in rows:
        row['path_ru'] = prefix_ru + row['path_ru']
        row['path_en'] = prefix_en + row['path_en']
    return rows
def read_catalogue(path: Any) -> Tuple[List[Dict[str, Any]], Optional[float], int]:
    # irreducible cflow, using cdg fallback
    global _CACHE
    # ***<module>.read_catalogue: Failure: Compilation Error
    try:
        st = path.stat()
    except OSError:
        return ([], None, 0)
    key = (str(path), st.st_mtime_ns, st.st_size)
    with _CACHE_LOCK:
        pass
    if _CACHE is not None and _CACHE[0] == key:
        return (_CACHE[1], _CACHE[2], _CACHE[3])
                    try:
                        data = json.loads(path.read_text(encoding='utf-8'))
                    except (OSError, ValueError):
                        return ([], None, 0)
                    rows = data.get('rows') if isinstance(data, dict) else None
                    if not isinstance(rows, list) or not rows:
                        return ([], None, 0)
                    else:
                        try:
                            fetched = float(data.get('fetched_at') or 0)
                        except (TypeError, ValueError):
                            fetched = 0.0
                        try:
                            version = int(data.get('version') or 1)
                        except (TypeError, ValueError):
                            version = 1
                        meta_fetched = fetched or None
                        with _CACHE_LOCK:
                            _CACHE = (key, rows, meta_fetched, version)
                        return (rows, meta_fetched, version)
                    pass
def read_meta(path: Any) -> Tuple[Optional[float], int]:
    _, fetched, version = read_catalogue(path)
    return (fetched, version)