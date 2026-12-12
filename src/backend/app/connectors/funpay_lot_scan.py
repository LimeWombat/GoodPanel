# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_lot_scan.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple
from app.connectors import funpay_lots_parse
logger = logging.getLogger(__name__)
SECTION_MAX_AGE = 1800.0
PARALLEL = 3
async def read_profile(conn: Any) -> Tuple[List[Dict[str, Any]], Set[str]]:
    from app.connectors.funpay import FunPayUnavailable
    try:
        res = await conn._http.get(f'{conn.BASE_URL}/users/{conn.user_id}/')
        if res.status_code != 200:
            raise FunPayUnavailable(f'FunPay: профиль продавца не прочитан (HTTP {res.status_code})', rate_limited=res.status_code == 429)
        else:
            return await asyncio.to_thread(funpay_lots_parse.parse_profile_lots, res.text, conn.currency)
    except FunPayUnavailable:
        raise
    except Exception as e:
        logger.warning(f'Error reading FunPay profile lots: {e}')
        raise FunPayUnavailable(f'FunPay: профиль продавца не прочитан ({e})') from e
async def fetch_trade_page(conn: Any, node_id: Any, strict: bool=False) -> List[Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.fetch_trade_page: Failure: Compilation Error
    from app.connectors import funpay as fp
    if not conn.session:
        conn._init_session()
    nid_str = str(node_id).strip()
    if not nid_str or not nid_str.isdigit():
        return []
    else:
        lots = []
        url = f'{conn.BASE_URL}/lots/{nid_str}/trade'
        res = None
        for attempt in range(3):
                res = await conn._http.get(url)
                if res.status_code == 200:
                    break
                if res.status_code == 429:
                    logger.debug(f'FunPay 429 on node {nid_str}, backoff attempt {attempt + 1}/3...')
                    if fp.FunPayThrottle.blocked_for(fp.FunPayThrottle.key(conn.proxy)) > 0:
                        break
                    else:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    if strict and res.status_code != 404:
                        raise fp.FunPayUnavailable(f'FunPay trade page {nid_str}: HTTP {res.status_code}')
                    else:
                        return []
                if res is not None and res.status_code == 429:
                    raise fp.FunPayUnavailable(f'FunPay trade page {nid_str}: HTTP 429', rate_limited=True)
                if not res or res.status_code != 200:
                    if strict:
                        raise fp.FunPayUnavailable(f'FunPay trade page {nid_str}: no answer')
                    else:
                        return []
                    lots = await asyncio.to_thread(funpay_lots_parse.parse_trade_page, res.text, nid_str, conn.currency, strict)
                        return lots
                except fp.FunPayUnavailable:
                    raise
                    except Exception as e:
                            logger.debug(f'Error fetching trade lots for node {nid_str}: {e}')
                            if strict:
                                raise fp.FunPayUnavailable(f'FunPay trade page {nid_str}: {e}') from e
async def candidate_nodes(conn: Any, discovered: Set[str]) -> Set[str]:
    from app.connectors import funpay as fp
    nodes = set(discovered)
    if fp._default_nodes_due(conn.user_id):
        nodes.update(fp.DEFAULT_FUNPAY_MONITORED_NODES)
    nodes.update(fp.get_persisted_funpay_nodes())
    try:
        nodes.update(await fp.get_db_candidate_funpay_nodes())
    except Exception as e:
        logger.debug(f'Could not load DB candidate nodes: {e}')
    return nodes
def merge_lots(profile_lots: List[Dict[str, Any]], section_lots: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    by_id = {}
    for p_lot in profile_lots:
        lid = p_lot.get('lot_id') or p_lot.get('id')
        if lid:
            by_id[str(lid)] = p_lot
    for lots in section_lots:
        for t_lot in lots:
            lid = t_lot.get('lot_id') or t_lot.get('id')
            if lid:
                existing = by_id.get(str(lid))
                if existing and existing.get('category') and (not t_lot.get('category') or t_lot['category'].startswith('Раздел #')):
                            t_lot['category'] = existing['category']
                by_id[str(lid)] = t_lot
    return list(by_id.values())
def remember_sections(lots: List[List[Dict[str, Any]]], known_nodes: Set[str] | None=None) -> None:
    # ***<module>.remember_sections: Failure: Different control flow
    from app.connectors import funpay as fp
    node_id = {str(x['node_id']) for part in lots for x in part if x.get('node_id')}
    with_lots = known_nodes | (set())
    if with_lots - fp.get_persisted_funpay_nodes():
        fp.save_persisted_funpay_nodes(with_lots)
def _with_kept(lots: List[Dict[str, Any]], kept: Dict[str, List[Dict[str, Any]]], fresh: Set[str], candidates: Set[str], profile_read: bool=True) -> List[Dict[str, Any]]:
    have = {str(x.get('lot_id') or x.get('id')) for x in lots}
    for node in sorted(candidates - fresh):
        for x in kept.get(node, []):
            lid = str(x.get('lot_id') or x.get('id') or '')
            if lid and lid not in have:
                    paused = not profile_read or x.get('status') == 'paused'
                    lots.append(x if paused else {**x, **{'is_active': False, 'status': 'paused'}})
                    have.add(lid)
    return lots
@dataclass
class ScanResult:
    lots: List[Dict[str, Any]]
    read_at: Dict[str, float]
    complete: bool
    pending: int = 0
    total: int = 0
    rate_limited: bool = False
    errors: List[str] = field(default_factory=list)
    observed_ids: Set[str] = field(default_factory=set)
async def scan_sections(conn: Any, prev_lots: List[Dict[str, Any]], read_at: Dict[str, float], max_age: float=SECTION_MAX_AGE, recheck_nodes: Set[str] | None=None) -> ScanResult:
    # ***<module>.scan_sections: Failure: Different control flow
    from app.connectors import funpay as fp
    profile_lots, discovered = await read_profile(conn)
    candidates = await candidate_nodes(conn, discovered)
    candidates.update((n for lot in prev_lots if (n := str(lot.get('node_id') or '')).isdigit()))
    key = fp.FunPayThrottle.key(conn.proxy)
    recheck_nodes = recheck_nodes or set()
    candidates.update(recheck_nodes)
    now = time.time()
    due = sorted((n for n in candidates if n in recheck_nodes or now - read_at.get(n, 0.0) >= max_age), key=lambda n: (n not in read_at, n not in discovered, read_at.get(n, 0.0), n))
    fresh = {}
    errors = []
    sem = asyncio.Semaphore(PARALLEL)
    async def _one(nid: str) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.scan_sections._one: Failure: Different control flow
        async with sem:
            if fp.FunPayThrottle.blocked_for(key) > 0 or any((getattr(e, 'rate_limited', False) for e in errors)):
                return
                try:
                    fresh[nid] = await conn.fetch_node_trade_lots(nid, strict=True)
                except fp.FunPayUnavailable as e:
                    errors.append(e)
    await asyncio.gather(*(_one(n) for n in due))
    new_read = {n: t for n, t in read_at.items() if n in candidates}
    for nid in fresh:
        new_read[nid] = time.time()
    kept = {}
    for x in prev_lots:
        kept.setdefault(str(x.get('node_id') or ''), []).append(x)
    remember_sections(list(fresh.values()), recheck_nodes)
    unread_due = set(due) - fresh.keys()
    now = time.time()
    pending = sum((1 for n in candidates if n in unread_due or now - new_read.get(n, 0.0) >= SECTION_MAX_AGE))
    if pending == 0 and candidates >= set(fp.DEFAULT_FUNPAY_MONITORED_NODES):
            fp._mark_default_nodes_scanned(conn.user_id)
    observed = merge_lots(profile_lots, list(fresh.values()))
    observed_ids = {str(x.get('id') or x.get('lot_id') or '') for x in observed}
    return ScanResult(lots=_with_kept(observed, kept, set(fresh), candidates, bool(profile_lots or discovered)), read_at=new_read, complete=pending == 0, pending=pending, total=len(candidates), rate_limited=any((str(e) for e in errors)) or fp.FunPayThrottle.blocked_for(key) > 0, errors=[observed_ids if observed_ids else None for observed_ids in lots], t=read_at, n=complete, x=total, List=t, Set=n)