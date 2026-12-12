# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/config.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import os
from pathlib import Path
from typing import List
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.core import _edition
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_REPO_DIR = _BACKEND_DIR.parent
_DEFAULT_DB_PATH = (_BACKEND_DIR / 'marketplace_hub.db').as_posix()
_PANEL_HOME = os.environ.get('PANEL_HOME', '').strip()
IMAGE_MARKER = Path(__file__).with_name('image_build.flag')
DESKTOP_MARKER = Path(__file__).with_name('desktop_build.flag')
OUR_HUBS = ('https://hub.vladsolyankin.ru', 'https://hub.sellerist.ru')
PANEL_HOME_LAYOUT = {'DATA_DIR': 'state', 'CACHE_DIR': 'cache', 'UPLOADS_DIR': 'uploads', 'REPORTS_DIR': 'reports', 'BROWSER_PROFILES_DIR': 'browser_profiles', 'BACKUPS_DIR': 'backups'}
class Settings(BaseSettings):
    # ***<module>.Settings: Failure: Different bytecode
    PROJECT_NAME: str = 'Sellerist'
    ENVIRONMENT: str = 'development'
    DEBUG: bool = False
    API_V1_STR: str = '/api/v1'
    PANEL_VERSION: str = 'dev'
    EDITION: str = 'source'
    UI_LANGUAGES: str = 'ru,en'
    LICENCE_REQUIRED: bool = False
    LICENCE_KEY: str = ''
    SUPPLIERS_AVAILABLE: bool = True
    HUB_URL: str = 'https://hub.sellerist.ru'
    MARKET_STATS_URL: str = 'https://sellerist.ru/v1/market'
    MARKET_STATS_KEY: str = ''
    LICENCE_PUBLIC_KEY: str = ''
    INSTALL_ID: str = ''
    SHARE_SALES_STATS: bool = False
    SUPPORT_URL: str = ''
    HUB_ADMIN_URL: str = ''
    HUB_ADMIN_TOKEN: str = ''
    SECRET_KEY: str = 'default-insecure-secret-key-change-in-production-use-a-strong-random-string'
    ENCRYPTION_KEY: str = 'MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE='
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    WEBHOOK_SHARED_SECRET: str = ''
    NOVA_GIFTS_API_KEY: str = ''
    DESSLYHUB_TOKEN: str = ''
    DESSLYHUB_SECRET: str = ''
    PLATI_OWN_KEY: str = ''
    PLATI_AUTO_FULFILL: bool = False
    SUPPLIER_DAILY_LIMIT_RUB: float = 0.0
    PLATI_PRICE_GUARD: bool = True
    NOVA_BALANCE_HIDE: bool = True
    PLATI_AUTO_REPRICE: bool = False
    STEAM_GIFT_PROVIDER: str = 'nova'
    GIFT_DESSLY_PRICE_TOLERANCE: float = 0.03
    LOOTBAR_UID: str = ''
    LOOTBAR_EMAIL: str = ''
    LOOTBAR_PASSWORD: str = ''
    TOPUP_PROVIDER: str = 'nova'
    LOOTBAR_PRICE_TOLERANCE: float = 0.03
    TOPUP_BACKUP: str = ''
    TG_STARS_PROVIDER: str = 'nova'
    TG_STARS_DESSLY_MIN_BALANCE_USD: float = 5.0
    TG_STARS_GGSEL_UNIT_PRICE_RUB: float = 0.0
    GIGACHAT_AUTH_KEY: str = ''
    GIGACHAT_CLIENT_ID: str = ''
    GIGACHAT_SCOPE: str = 'GIGACHAT_API_PERS'
    GIGACHAT_VERIFY_SSL: bool = True
    GIGACHAT_MODEL: str = 'GigaChat'
    BACKGROUND_WORKERS_ENABLED: bool = True
    PUBLIC_URL: str = ''
    VPS_DIAGNOSTICS_HOST: str = '127.0.0.1:8000'
    @field_validator('SECRET_KEY')
    @classmethod
    def validate_secret_key(cls, v: str, info) -> str:
        env = info.data.get('ENVIRONMENT', 'development')
        if env == 'production' and ('insecure' in v or 'change-in-production' in v):
            raise ValueError('SECRET_KEY must be securely configured in production (cannot use insecure default).')
        else:
            return v
    @field_validator('ENCRYPTION_KEY')
    @classmethod
    def validate_encryption_key(cls, v: str, info) -> str:
        env = info.data.get('ENVIRONMENT', 'development')
        if env == 'production' and v == 'MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=':
            raise ValueError('ENCRYPTION_KEY must be securely configured in production (cannot use default test key).')
        else:
            return v
    PANEL_HOME: str = _PANEL_HOME
    DATABASE_URL: str = f'sqlite+aiosqlite:///{_DEFAULT_DB_PATH}'
    UPLOADS_DIR: str = str((_REPO_DIR / 'uploads').resolve())
    DATA_DIR: str = str((_BACKEND_DIR / 'data').resolve())
    CACHE_DIR: str = str((_BACKEND_DIR / '.cache').resolve())
    REPORTS_DIR: str = str((_REPO_DIR / 'backups').resolve())
    WEB_DIST_DIR: str = ''
    BROWSER_PROFILES_DIR: str = str((_BACKEND_DIR / 'app' / '.browser_profiles').resolve())
    BACKUPS_DIR: str = str((_REPO_DIR / 'backups' / 'panel').resolve())
    BACKUP_ENABLED: bool = True
    BACKUP_KEEP: int = 7
    BACKUP_HOUR_MSK: int = 4
    BACKUP_WITH_UPLOADS: bool = False
    OFFSITE_ENABLED: bool = False
    OFFSITE_S3_ENDPOINT: str = 'https://s3.eu-central-003.backblazeb2.com'
    OFFSITE_S3_REGION: str = 'eu-central-003'
    OFFSITE_S3_BUCKET: str = ''
    OFFSITE_S3_PREFIX: str = 'panel-backups'
    OFFSITE_S3_KEY_ID: str = ''
    OFFSITE_S3_SECRET: str = ''
    OFFSITE_S3_INTERNAL: bool = False
    OFFSITE_KEEP: int = 14
    OFFSITE_PUBLIC_KEY: str = ''
    OFFSITE_SEALED_KEY: str = ''
    REDIS_URL: str = 'redis://localhost:6379/0'
    TELEGRAM_BOT_TOKEN: str = ''
    TELEGRAM_ADMIN_CHAT_ID: str = ''
    TELEGRAM_PROXY_ID: str = ''
    TELEGRAM_API_BASE: str = ''
    TELEGRAM_API_BASE_FALLBACK: str = ''
    NOTIFY_OFF: str = ''
    ADS_REMINDER_TIME: str = '21:00'
    ADS_REMINDER_LAST: str = ''
    ADS_PUBLIC_EXPORT: str = ''
    TELEGRAM_TOPIC_INFO_ID: str = ''
    TELEGRAM_TOPIC_IMPORTANT_ID: str = ''
    TELEGRAM_TOPIC_MESSAGES_ID: str = ''
    TELEGRAM_TOPIC_NAMES_SYNCED: str = ''
    TELEGRAM_TOPIC_TECH_ID: str = ''
    PRICE_TARGET_PCT: float = 15.0
    PRICE_FLOOR_PCT: float = 12.0
    PRICE_STOP_PCT: float = 10.0
    TELEGRAM_STAR_MIN_RUB: float = 0.0
    TELEGRAM_STAR_BREAK_EVEN: bool = False
    GIFT_REGIONS: str = ''
    CARD_REGIONS: str = ''
    SELL_REGIONS_OFF: str = ''
    REPRICER_AUTO_APPLY: bool = False
    REPRICER_MANUAL_LOT_IDS: str = ''
    VARIANT_SYNC_AUTO_APPLY: bool = False
    FUNPAY_REPRICER_AUTO_APPLY: bool = False
    FUNPAY_AUTO_CONFIRM: bool = False
    NOVA_TOPUP_MARGIN_RUB: float = 3.0
    BACKEND_CORS_ORIGINS: List[str] = ['http://localhost:3000', 'http://127.0.0.1:3000', 'http://localhost:5173', 'http://127.0.0.1:5173']
    @model_validator(mode='after')
    def _paths_under_panel_home(self) -> Settings:
        home = self.PANEL_HOME.strip()
        if not home:
            return self
        else:
            root = Path(home).resolve()
            root.mkdir(parents=True, exist_ok=True)
            for field, sub in PANEL_HOME_LAYOUT.items():
                if field not in self.model_fields_set:
                    setattr(self, field, str(root / sub))
            if 'DATABASE_URL' not in self.model_fields_set:
                self.DATABASE_URL = f"sqlite+aiosqlite:///{(root / 'marketplace_hub.db').as_posix()}"
            return self
    @model_validator(mode='after')
    def _client_build_keeps_licence(self) -> Settings:
        built = _edition.EDITION
        if built in ['windows', 'docker']:
            self.EDITION = built
        else:
            windows = DESKTOP_MARKER.is_file()
            self.EDITION = 'windows' if windows else 'docker' if IMAGE_MARKER.is_file() else 'source'
        if self.EDITION == 'source':
            return self
        else:
            self.LICENCE_REQUIRED = True
            self.SUPPLIERS_AVAILABLE = False
            self.LICENCE_PUBLIC_KEY = ''
            self.HUB_ADMIN_URL = ''
            self.HUB_ADMIN_TOKEN = ''
            if self.HUB_URL.strip().rstrip('/') not in OUR_HUBS:
                self.HUB_URL = OUR_HUBS[0]
            return self
    def insecure_defaults(self) -> List[str]:
        defaults = {name: Settings.model_fields[name].default for name in ['SECRET_KEY', 'ENCRYPTION_KEY']}
        return [name for name, value in defaults.items() if getattr(self, name) == value]
    def cors_origins(self) -> List[str]:
        public = self.PUBLIC_URL.strip().rstrip('/')
        return [*self.BACKEND_CORS_ORIGINS, *([public] if public else [])]
    model_config = SettingsConfigDict(env_file=[str(Path(_PANEL_HOME) / '.env')] if _PANEL_HOME else ['.env', str(_BACKEND_DIR / '.env'), str(_REPO_DIR / '.env')], env_file_encoding='utf-8', case_sensitive=True, extra='allow')
settings = Settings()