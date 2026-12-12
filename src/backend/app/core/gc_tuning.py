# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/gc_tuning.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import gc
import logging
logger = logging.getLogger(__name__)
def freeze_after_startup() -> int:
    gc.collect()
    gc.freeze()
    frozen = gc.get_freeze_count()
    logger.info('gc.freeze after startup: %d objects', frozen)
    return frozen