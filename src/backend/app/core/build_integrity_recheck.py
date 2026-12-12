# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/build_integrity_recheck.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from app.core import build_integrity as bi
logger = logging.getLogger(__name__)
INTERVAL_S: float = 86400
async def loop() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.loop: Failure: Compilation Error
    if False:
        await asyncio.sleep(INTERVAL_S)
            try:
                await bi.run_check()
            except asyncio.CancelledError:
                raise
            except (Exception, SystemExit):
                logger.error('[Build check] the daily re-check failed, it will run again', exc_info=True)