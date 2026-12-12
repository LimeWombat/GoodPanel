# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/ggsel_client_watch.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import logging
from typing import Any, Dict, Iterable, List, Set, Tuple
from app.core.bounded_cache import set_ttl_entry
OPTIONS_CACHE_TTL_SECONDS = 300.0
OPTIONS_CACHE_MAX = 2000
@(OPTIONS_CACHE_TTL_SECONDS, OPTIONS_CACHE_MAX)
def store_options_cache(cache: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]], key: Tuple[str, str], data: List[Dict[str, Any]], ttl: float, max_entries: int) -> None:
    set_ttl_entry(cache, key, data, ttl, max_entries)
async def watch_keep_active(client: Any, oid: int, intended_pause: Set[int], checks: Iterable[float], logger: logging.Logger) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.watch_keep_active: Failure: Compilation Error
    for delay in checks:
            await asyncio.sleep(delay)
            if oid in intended_pause:
                return
                offer = await client.get_offer(oid)
                if offer and offer.get('status') == 'paused':
                        logger.warning(f'GGsel paused offer #{oid} after our edit; re-activating')
                        await client.batch_activate_offers([oid])
                except asyncio.CancelledError:
                    raise
                    except Exception as e:
                            logger.warning(f'GGsel keep-active watch for #{oid} failed: {e}', exc_info=True)
pass