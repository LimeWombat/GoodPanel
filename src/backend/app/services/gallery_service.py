# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/gallery_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import base64
import json
import logging
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.core.config import settings
logger = logging.getLogger('hub.gallery')
BUILTIN_LOGOS = [{'id': 'steam', 'name': 'Steam', 'category': 'gaming', 'icon': '🎮', 'is_builtin': True, 'url': '/builtin_logo/steam'}, {'id': 'telegram_stars', 'name': 'Telegram Stars', 'category': 'currency', 'icon': '⭐', 'is_builtin': True, 'url': '/builtin_logo/telegram_stars'}, {'id': 'gamepad', 'name': 'Gamepad (Универсальный)', 'category': 'gaming', 'icon': '🕹️', 'is_builtin': True, 'url': '/builtin_logo/gamepad'}, {'id': 'playstation', 'name': 'PlayStation (PSN)', 'category': 'console', 'icon': '🔷', 'is_builtin': True, 'url': '/builtin_logo/playstation'}, {'id': 'xbox', 'name': 'Xbox Live', 'category': 'console', 'icon': '🟩', 'is_builtin': True, 'url': '/builtin_logo/xbox'}, {'id': 'epic_games', 'name': 'Epic Games', 'category': 'gaming', 'icon': '⚡', 'is_builtin': True, 'url': '/builtin_logo/epic_games'}, {'id': 'discord', 'name': 'Discord', 'category': 'social', 'icon': '💬', 'is_builtin': True, 'url': '/builtin_logo/discord'}, {'id': 'vk_play', 'name': 'VK Play', 'category': 'gaming', 'icon': '🔴', 'is_builtin': True, 'url': '/builtin_logo/vk_play'}]
DEFAULT_SERVER_POOLS: List[Dict[str, Any]] = [{'id': 'presets', 'name': '🎨 Пресеты стоков', 'category': 'presets', 'covers': ['/master_stock_homer.png'], 'description': 'Серверные и пользовательские стоковые изображения без текста'}, {'id': 'logos', 'name': '🛡️ Логотипы и бренды', 'category': 'logos', 'covers': [], 'description': 'Серверные и загруженные логотипы игровых платформ и сервисов'}, {'id': 'gamekeys', 'name': '🎮 Игровые ключи', 'category': 'gamekeys', 'covers': [], 'description': 'Пул обложек для PC-ключей (Steam, EA, Epic, Ubisoft)'}, {'id': 'steam_gifts', 'name': '🎁 Steam Gifts', 'category': 'steam_gifts', 'covers': [], 'description': 'Пул обложек для подарков Steam Gifts & DLC'}, {'id': 'giftcards', 'name': '💳 Подарочные карты', 'category': 'giftcards', 'covers': [], 'description': 'Пул обложек для карт пополнения Steam, PSN, Apple, Xbox'}, {'id': 'mobile', 'name': '💎 Игровой донат', 'category': 'mobile', 'covers': [], 'description': 'Пул обложек для мобильного доната (Brawl Stars, Genshin, PUBG)'}, {'id': 'telegram', 'name': '✈️ Telegram Stars & Premium', 'category': 'telegram', 'covers': [], 'description': 'Пул обложек для Telegram Stars и Telegram Premium'}, {'id': 'steam_topup', 'name': '⚡ Steam Пополнение', 'category': 'steam_topup', 'covers': [], 'description': 'Пул обложек для пополнения кошелька Steam по логину'}]
MAX_IMAGE_SIZE_BYTES = 5242880
MAX_BASE64_PAYLOAD_CHARS = 8388608
def validate_and_detect_image_format(content: bytes) -> str:
    if len(content) > MAX_IMAGE_SIZE_BYTES:
        raise ValueError(f'Image exceeds maximum size limit of {MAX_IMAGE_SIZE_BYTES // 1048576}MB')
    else:
        if len(content) < 12:
            raise ValueError('File is too small to be a valid image')
        else:
            if content.startswith(b'\x89PNG\r\n\x1a\n'):
                return '.png'
            else:
                if content.startswith(b'\xff\xd8\xff'):
                    return '.jpg'
                else:
                    if content.startswith(b'RIFF') and content[8:12] == b'WEBP':
                        return '.webp'
                    else:
                        raise ValueError('Unsupported or invalid image format. Only PNG, JPG, and WEBP are allowed.')
def decode_base64_image(base64_data: str) -> bytes:
    if not base64_data:
        raise ValueError('Missing base64 data')
    else:
        if len(base64_data) > MAX_BASE64_PAYLOAD_CHARS:
            raise ValueError(f'Payload exceeds maximum allowed size of {MAX_BASE64_PAYLOAD_CHARS // 1048576}MB')
        else:
            if ',' in base64_data:
                _, base64_data = base64_data.split(',', 1)
            try:
                data = base64.b64decode(base64_data, validate=True)
            except Exception as e:
                raise ValueError(f'Invalid base64 encoding: {e}')
            if len(data) > MAX_IMAGE_SIZE_BYTES:
                raise ValueError(f'Decoded image exceeds maximum size limit of {MAX_IMAGE_SIZE_BYTES // 1048576}MB')
            else:
                return data
def _safe_resolve_child(base_dir: Path, filename: str) -> Optional[Path]:
    # irreducible cflow, using cdg fallback
    # ***<module>._safe_resolve_child: Failure: Compilation Error
    if not filename or '..' in filename or '/' in filename or ('\\' in filename):
        return None
    else:
        clean_name = Path(filename).name
        if not clean_name or clean_name in ('.', '..') or clean_name != filename:
            return None
        else:
            resolved_base = base_dir.resolve()
            resolved_target = (base_dir / clean_name).resolve()
    if not resolved_target.is_relative_to(resolved_base):
        return
        return resolved_target
        except AttributeError:
            if not str(resolved_target).startswith(str(resolved_base)):
                return
                pass
class GalleryService:
    def __init__(self):
        self.presets_dir = Path(settings.UPLOADS_DIR) / 'gallery' / 'presets'
        self.logos_dir = Path(settings.UPLOADS_DIR) / 'gallery' / 'logos'
        self.covers_dir = Path(settings.UPLOADS_DIR) / 'gallery' / 'covers'
        self.pools_file = Path(settings.UPLOADS_DIR) / 'gallery' / 'cover_pools.json'
        self.presets_dir.mkdir(parents=True, exist_ok=True)
        self.logos_dir.mkdir(parents=True, exist_ok=True)
        self.covers_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_default_presets()
    def _ensure_default_presets(self):
        # ***<module>.GalleryService._ensure_default_presets: Failure: Different control flow
        default_dst = self.presets_dir / 'master_stock_homer.png'
        if not default_dst.exists():
            possible_sources = [Path(__file__).resolve().parent.parent / 'assets' / 'references' / 'master_stock_homer.png', Path(settings.UPLOADS_DIR).parent / 'frontend' / 'public' / 'master_stock_homer.png']
            for src in possible_sources:
                if src.exists():
                    try:
                        shutil.copyfile(src, default_dst)
                        logger.info(f'Copied master stock homer from {src} to {default_dst}')
                    except Exception as e:
                        logger.warning(f'Could not copy default preset: {e}')
                    else:
                        pass
    def list_presets(self) -> List[Dict[str, Any]]:
        self._ensure_default_presets()
        presets = []
        if (self.presets_dir / 'master_stock_homer.png').exists():
            presets.append({'id': 'master_stock_homer', 'name': 'Маскот по умолчанию', 'filename': 'master_stock_homer.png', 'url': '/master_stock_homer.png', 'is_default': True, 'created_at': 1726500000})
        if self.presets_dir.exists():
            for entry in sorted(self.presets_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if entry.is_file() and entry.suffix.lower() in ['.png', '.jpg', '.jpeg', '.webp']:
                        if entry.name == 'master_stock_homer.png':
                            continue
                        else:
                            presets.append({'id': entry.stem, 'name': entry.stem.replace('_', ' ').title(), 'filename': entry.name, 'url': f'/static/gallery/presets/{entry.name}', 'is_default': False, 'size_bytes': entry.stat().st_size, 'created_at': int(entry.stat().st_mtime)})
        return presets
    def save_preset_image(self, file_content: bytes, original_filename: str, title: Optional[str]=None) -> Dict[str, Any]:
        ext = validate_and_detect_image_format(file_content)
        clean_slug = uuid.uuid4().hex[:10]
        if title:
            clean_title = ''.join((c for c in title if c.isalnum() or c in ['-', '_'])).strip()
            if clean_title:
                clean_slug = f'{clean_title[:30]}_{clean_slug[:6]}'
        filename = f'preset_{clean_slug}{ext}'
        target_path = self.presets_dir / filename
        with open(target_path, 'wb') as f:
            f.write(file_content)
        return {'id': target_path.stem, 'name': title or target_path.stem.replace('_', ' ').title(), 'filename': filename, 'url': f'/static/gallery/presets/{filename}', 'is_default': False, 'size_bytes': len(file_content), 'created_at': int(target_path.stat().st_mtime)}
    def save_preset_base64(self, base64_data: str, title: Optional[str]=None) -> Dict[str, Any]:
        data = decode_base64_image(base64_data)
        return self.save_preset_image(data, 'preset.png', title)
    def delete_preset(self, filename: str) -> bool:
        if filename in ['master_stock_homer.png']:
            return False
        else:
            target = _safe_resolve_child(self.presets_dir, filename)
            deleted = False
            if target is not None and target.exists() and target.is_file():
                        target.unlink()
                        deleted = True
            self.remove_url_from_pools(filename)
            return deleted
    def list_logos(self) -> List[Dict[str, Any]]:
        logos = list(BUILTIN_LOGOS)
        if self.logos_dir.exists():
            for entry in sorted(self.logos_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if entry.is_file() and entry.suffix.lower() in ['.png', '.jpg', '.jpeg', '.webp']:
                        logos.append({'id': f'custom_{entry.stem}', 'name': entry.stem.replace('logo_', '').replace('_', ' ').title(), 'filename': entry.name, 'category': 'custom', 'icon': '📁', 'is_builtin': False, 'url': f'/static/gallery/logos/{entry.name}', 'size_bytes': entry.stat().st_size, 'created_at': int(entry.stat().st_mtime)})
        return logos
    def save_logo_image(self, file_content: bytes, original_filename: str, title: Optional[str]=None) -> Dict[str, Any]:
        ext = validate_and_detect_image_format(file_content)
        clean_slug = uuid.uuid4().hex[:10]
        if title:
            clean_title = ''.join((c for c in title if c.isalnum() or c in ['-', '_'])).strip()
            if clean_title:
                clean_slug = f'{clean_title[:30]}_{clean_slug[:6]}'
        filename = f'logo_{clean_slug}{ext}'
        target_path = self.logos_dir / filename
        with open(target_path, 'wb') as f:
            f.write(file_content)
        return {'id': f'custom_{target_path.stem}', 'name': title or target_path.stem.replace('logo_', '').replace('_', ' ').title(), 'filename': filename, 'category': 'custom', 'icon': '📁', 'is_builtin': False, 'url': f'/static/gallery/logos/{filename}', 'size_bytes': len(file_content), 'created_at': int(target_path.stat().st_mtime)}
    def save_logo_base64(self, base64_data: str, title: Optional[str]=None) -> Dict[str, Any]:
        data = decode_base64_image(base64_data)
        return self.save_logo_image(data, 'logo.png', title)
    def delete_logo(self, filename: str) -> bool:
        target = _safe_resolve_child(self.logos_dir, filename)
        deleted = False
        if target is not None and target.exists() and target.is_file():
                    target.unlink()
                    deleted = True
        self.remove_url_from_pools(filename)
        return deleted
    def save_cover_base64(self, base64_data: str, pool_id: Optional[str]=None, title: Optional[str]=None) -> Dict[str, Any]:
        data = decode_base64_image(base64_data)
        ext = validate_and_detect_image_format(data)
        filename = f'cover_{uuid.uuid4().hex[:12]}{ext}'
        target_path = self.covers_dir / filename
        with open(target_path, 'wb') as f:
            f.write(data)
        cover_url = f'/static/gallery/covers/{filename}'
        if pool_id:
            pools = self.get_cover_pools()
            target_pool = next((p for p in pools if p.get('id') == pool_id), None)
            if target_pool is not None:
                if 'covers' not in target_pool or not isinstance(target_pool['covers'], list):
                    target_pool['covers'] = []
                if cover_url not in target_pool['covers']:
                    target_pool['covers'].append(cover_url)
                self.save_cover_pools(pools)
        return {'id': target_path.stem, 'filename': filename, 'url': cover_url, 'pool_id': pool_id, 'size_bytes': len(data), 'created_at': int(target_path.stat().st_mtime)}
    def delete_cover(self, filename: str) -> bool:
        file_deleted = False
        target = _safe_resolve_child(self.covers_dir, filename)
        if target is not None and target.exists() and target.is_file():
                    target.unlink()
                    file_deleted = True
        pools_modified = self.remove_url_from_pools(filename)
        return file_deleted or pools_modified
    def get_cover_pools(self) -> List[Dict[str, Any]]:
        pools = []
        if self.pools_file.exists():
            try:
                with open(self.pools_file, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                    if isinstance(loaded, list):
                        pools = loaded
            except Exception as e:
                logger.error(f'Failed to read cover_pools.json: {e}', exc_info=True)
                pools = []
        if not pools:
            pools = [dict(p) for p in DEFAULT_SERVER_POOLS]
            self.save_cover_pools(pools)
            return pools
        else:
            existing_ids = {p.get('id') for p in pools if isinstance(p, dict)}
            for def_pool in DEFAULT_SERVER_POOLS:
                if def_pool['id'] not in existing_ids:
                    pools.append(dict(def_pool))
            return pools
    def save_cover_pools(self, pools: List[Dict[str, Any]]) -> bool:
        try:
            self.pools_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = self.pools_file.with_suffix('.tmp')
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(pools, f, ensure_ascii=False, indent=2)
            tmp_file.replace(self.pools_file)
        except Exception as e:
            logger.error(f'Failed to save cover_pools.json: {e}', exc_info=True)
            return False
        return True
    def remove_url_from_pools(self, url_or_filename: str) -> bool:
        if not url_or_filename:
            return False
        else:
            clean_target = url_or_filename.strip()
            filename_only = Path(clean_target).name
            pools = self.get_cover_pools()
            modified = False
            for p in pools:
                if not isinstance(p, dict):
                    continue
                else:
                    covers = p.get('covers', [])
                    if not isinstance(covers, list):
                        continue
                    else:
                        new_covers = [c for c in covers if c != clean_target and Path(c).name != filename_only]
                        if len(new_covers) != len(covers):
                            p['covers'] = new_covers
                            modified = True
            if modified:
                self.save_cover_pools(pools)
            return modified
gallery_service = GalleryService()