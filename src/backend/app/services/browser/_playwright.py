# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/_playwright.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# irreducible cflow, using cdg fallback
from typing import TYPE_CHECKING, Any
from app.core.i18n import tr
if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
    from playwright.sync_api import Error as PlaywrightError
    __all__ = ['Browser', 'BrowserContext', 'Page', 'PlaywrightError', 'sync_playwright']
        except ImportError:
            Browser = BrowserContext = Page = Any
            class PlaywrightError(Exception):
                pass
            def sync_playwright() -> Any:
                raise RuntimeError(tr('Браузерная часть не входит в эту сборку панели (нет пакета playwright)'))
                pass