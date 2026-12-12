# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_category_min.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from typing import Any, Dict, Optional
logger = logging.getLogger(__name__)
TTL_SECONDS = 21600
LIST_STATUSES = ('active', 'paused,on_review,moderation_failed,black_listed')
CONCURRENCY = 4
_cache: Dict[str, Any] = {'at': 0.0, 'map': {}, 'tried': -1000000000.0}
_inflight: Dict[str, Any] = {'task': None, 'done_once': False}
RETRY_SECONDS = 600
def peek() -> Dict[int, float]:
    return dict(_cache['map'])
def first_load_running() -> bool:
    running = _inflight['task']
    return running is not None and (not running.done()) and (not _inflight['done_once'])
def floor_for(min_prices: Optional[Dict[int, float]], offer: Dict[str, Any]) -> float:
    cat_id = (offer.get('category') or {}).get('id')
    try:
        return float((min_prices or {}).get(int(cat_id), 0.0)) if cat_id else 0.0
    except (TypeError, ValueError):
        return 0.0
async def _web_offers(client: Any, status: str) -> list:
    # irreducible cflow, using cdg fallback
    # ***<module>._web_offers: Failure: Compilation Error
    items = []
    page = 1
        res = await client.ads_offers(status, page, 100)
        got = res.get('data') or []
            items += got
            if len(got) < 100:
                return items
            else:
                page += 1
async def load_min_prices(client: Any=None, force: bool=False, wait: bool=False) -> Dict[int, float]:
    now = time.monotonic()
    if not force and _cache['map'] and (now - _cache['at'] < TTL_SECONDS):
        return dict(_cache['map'])
    else:
        running = _inflight['task']
        if running is not None and (not running.done()) and (running.get_loop() is asyncio.get_running_loop()):
            if force or (wait and (not _inflight['done_once'])):
                return dict(await asyncio.shield(running))
            else:
                return dict(_cache['map'])
        else:
            if not force and now - _cache['tried'] < RETRY_SECONDS and (not wait or _inflight['done_once']):
                return dict(_cache['map'])
            else:
                _cache['tried'] = now
                from app.core.background import spawn
                task = spawn(_refresh(client), name='ggsel-category-min')
                _inflight['task'] = task
                return dict(await asyncio.shield(task))
async def _refresh(client: Any) -> Dict[int, float]:
    # irreducible cflow, using cdg fallback
    # ***<module>._refresh: Failure: Compilation Error
    loaded = False
        if client is None:
            from app.services.ads_stats_collector import default_client_factory
            client = await default_client_factory()
        if client is None:
            logger.warning('[CategoryMin] no GGSel account with panel cookies: minimum prices not refreshed')
            return dict(_cache['map'])
                if loaded:
                    _inflight['done_once'] = True
            one_per_category = {}
            for status in LIST_STATUSES:
                for it in await _web_offers(client, status):
                    one_per_category.setdefault(it.get('category_id'), it.get('id'))
            found = {}
            seen = set()
            unread = []
            sem = asyncio.Semaphore(CONCURRENCY)
            async with client._get_web_client() as web:
                async def read(web_offer_id: Any) -> None:
                    # irreducible cflow, using cdg fallback
                    # ***<module>._refresh.read: Failure: Compilation Error
                    async with sem:
                        for _ in range(3):
                                    res = await web.get(f'{client.BASE_URL_WEB}/offers/{web_offer_id}')
                                    if res.status_code == 200:
                                        cat = (res.json().get('data') or {}).get('category') or {}
                                        digi, minimum = (cat.get('ggsel_digi_catalog'), cat.get('min_offer_price'))
                                        if digi:
                                            seen.add(int(digi))
                                        if digi and minimum:
                                                found[int(digi)] = float(minimum)
                                            return
                                            await asyncio.sleep(1)
                                unread.append(web_offer_id)
                                        except Exception as e:
                                                logger.debug(f'[CategoryMin] offer {web_offer_id}: {e}')
                await asyncio.gather(*[read(i) for i in one_per_category.values() if i])
                retry, unread[:] = (list(unread), [])
                await asyncio.gather(*[read(i) for i in retry])
                        loaded = bool(seen)
                        if found:
                            if unread:
                                kept = {k: v for k, v in _cache['map'].items() if k not in seen and k not in found} if {} else {}
                            _cache['map'], _cache['at'] = ({**kept, **found}, time.monotonic())
                            logger.info(f'[CategoryMin] {len(found)} categories with a minimum offer price' + (f'; {len(unread)} offers unread, {len(kept)} minimums kept from the last map' if unread else ''))
                                if loaded:
                                    _inflight['done_once'] = True
                                return dict(_cache['map'])
                except Exception as e:
                        logger.warning(f'[CategoryMin] could not refresh minimum prices: {e}', exc_info=True)