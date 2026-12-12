# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_store_region.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import os
import time
from typing import Dict, Iterable, List, Optional, Tuple
import httpx
from app.core.config import settings
from app.core.paths import nova_cache_dir, shipped_file
logger = logging.getLogger(__name__)
CACHE_DIR = str(nova_cache_dir())
CACHE_FILE = os.path.join(CACHE_DIR, 'steam_store_region.json')
GAMEKEYS_FILE = os.path.join(CACHE_DIR, 'gamekeys.json')
VERDICTS_FILE = str(shipped_file('key_ru_verdicts.json'))
LOCAL_VERDICTS_NAME = 'key_ru_verdicts.local.json'
CHECK_TTL_SECONDS = 86400
CHECKED_COUNTRIES = ('RU', 'BY')
APPDETAILS_URL = 'https://store.steampowered.com/api/appdetails'
class SteamStoreRegion:
    _cache: Dict[str, Dict] = {}
    _loaded = False
    _mtime = 0.0
    _shipped: Tuple[tuple, Dict[str, Dict]] = ((), {})
    _local: Tuple[tuple, Dict[str, Dict]] = ((), {})
    _appids: Dict[str, int] = {}
    _appids_mtime = 0.0
    @classmethod
    def _load(cls) -> None:
        try:
            mtime = os.path.getmtime(CACHE_FILE)
        except OSError:
            cls._loaded = True
            return None
        if cls._loaded and mtime == cls._mtime:
            return
        else:
            try:
                with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                    disk = json.load(f)
            except (OSError, ValueError) as e:
                logger.warning(f'[SteamStoreRegion] Failed to load cache: {e}')
                return None
            cls._loaded, cls._mtime = (True, mtime)
            if not isinstance(disk, dict):
                return
            else:
                for appid, entry in disk.items():
                    mine = cls._cache.get(appid)
                    if not mine or float(entry.get('checked_at', 0)) >= float(mine.get('checked_at', 0)):
                        cls._cache[appid] = entry
    @classmethod
    def _save(cls) -> None:
        cls._load()
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            tmp = f'{CACHE_FILE}.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(cls._cache, f, ensure_ascii=False, indent=1)
            os.replace(tmp, CACHE_FILE)
            cls._mtime = os.path.getmtime(CACHE_FILE)
        except OSError as e:
            logger.warning(f'[SteamStoreRegion] Failed to save cache: {e}')
    @classmethod
    def appid_for(cls, game_id: str) -> Optional[int]:
        # ***<module>.SteamStoreRegion.appid_for: Failure: Different control flow
        try:
            mtime = os.path.getmtime(GAMEKEYS_FILE)
        except OSError:
            return cls._appids.get(game_id)
        if mtime != cls._appids_mtime:
            try:
                with open(GAMEKEYS_FILE, 'r', encoding='utf-8') as f:
                    items = json.load(f)
                cls._appids = {str(k.get('game_id')): int(k['appid']) for k in items if isinstance(k, dict) and k.get('game_id') and str(k.get('appid') or '').isdigit()}
                cls._appids_mtime = mtime
            except (OSError, ValueError, TypeError) as e:
                logger.warning(f'[SteamStoreRegion] Failed to read gamekeys cache: {e}')
        return cls._appids.get(game_id)
    @classmethod
    def blocked_countries(cls, appid: Optional[int]) -> List[str]:
        if not appid:
            return []
        else:
            cls._load()
            entry = cls._cache.get(str(appid)) or {}
            return [c for c in CHECKED_COUNTRIES if entry.get(c) is False]
    @classmethod
    def verdict(cls, game_id: str) -> Optional[List[str]]:
        v = cls.local_verdicts().get(game_id) or cls.shipped_verdicts().get(game_id)
        if not isinstance(v, dict):
            return
        else:
            return [c for c in CHECKED_COUNTRIES if v.get(c.lower()) is False]
    @staticmethod
    def local_verdicts_file() -> str:
        return os.path.join(settings.DATA_DIR, LOCAL_VERDICTS_NAME)
    @classmethod
    def _read_games(cls, path: str) -> Optional[Dict[str, Dict]]:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                games = json.load(f).get('games') or {}
        except (OSError, ValueError, AttributeError) as e:
            logger.warning(f'[SteamStoreRegion] Failed to read verdicts {path}: {e}')
            return None
        return {str(k): v for k, v in games.items() if isinstance(v, dict)}
    @classmethod
    def shipped_verdicts(cls) -> Dict[str, Dict]:
        try:
            key = (VERDICTS_FILE, os.path.getmtime(VERDICTS_FILE))
        except OSError:
            return {}
        if key != cls._shipped[0]:
            games = cls._read_games(VERDICTS_FILE)
            if games is not None:
                cls._shipped = (key, games)
        return cls._shipped[1]
    @classmethod
    def local_verdicts(cls) -> Dict[str, Dict]:
        path = cls.local_verdicts_file()
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            cls._local = ((), {})
            return {}
        if key != cls._local[0]:
            games = cls._read_games(path)
            if games is not None:
                cls._local = (key, games)
        return cls._local[1]
    @classmethod
    def verdicts(cls) -> Dict[str, Dict]:
        return {**cls.shipped_verdicts(), **cls.local_verdicts()}
    @classmethod
    def save_local_verdicts(cls, games: Dict[str, Dict]) -> None:
        path = cls.local_verdicts_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f'{path}.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'games': games}, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
        cls._local = ((path, os.path.getmtime(path)), dict(games))
    @classmethod
    def blocked_for_game(cls, game_id: str, appid: Optional[int]=None) -> List[str]:
        v = cls.verdict(game_id)
        if v is not None:
            return v
        else:
            return cls.blocked_countries(appid or cls.appid_for(game_id))
    @staticmethod
    async def _sold_in(client: httpx.AsyncClient, appid: int, cc: str) -> Optional[bool]:
        # irreducible cflow, using cdg fallback
        try:
            r = await client.get(APPDETAILS_URL, params={'appids': appid, 'cc': cc, 'filters': 'basic'})
        except httpx.HTTPError:
            return
        if r.status_code != 200:
            return
        else:
            try:
                data = r.json()
            except ValueError:
                return
            if not isinstance(data, dict) or not data:
                return None
            else:
                entry = data.get(str(appid)) or next(iter(data.values()))
                if not isinstance(entry, dict) or 'success' not in entry:
                    return None
                else:
                    return bool(entry['success'])
    @classmethod
    async def refresh(cls, appids: Iterable[int], max_checks: int=40, delay_seconds: float=1.5, force: bool=False) -> Dict[int, List[str]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.SteamStoreRegion.refresh: Failure: Different control flow
        cls._load()
        now = time.time()
        todo = sorted({int(a) for a in appids if a}, key=lambda a: float((cls._cache.get(str(a)) or {}).get('checked_at', 0)))
        if not force:
            todo = [a for a in todo if now - float((cls._cache.get(str(a)) or {}).get('checked_at', 0)) >= CHECK_TTL_SECONDS]
        changed = {}
        async with httpx.AsyncClient(timeout=20, headers={'Accept-Language': 'en'}) as client:
            for appid in todo[:max_checks]:
                before = cls.blocked_countries(appid)
                entry = dict(cls._cache.get(str(appid)) or {})
                complete = True
                for cc in CHECKED_COUNTRIES:
                    sold = await cls._sold_in(client, appid, cc.lower())
                    if sold is None:
                        complete = False
                    else:
                        entry[cc] = sold
                    await asyncio.sleep(delay_seconds)
                if complete:
                    entry['checked_at'] = now
                cls._cache[str(appid)] = entry
                after = cls.blocked_countries(appid)
                if after != before:
                    changed[appid] = after
                    if todo:
                        cls._save()
                    return changed