# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/base.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from app.db.session import async_session_factory
from app.models.plugin_config import PluginConfig
logger = logging.getLogger(__name__)
class BasePlugin(ABC):
    plugin_id: str = 'base'
    name: str = 'Base Plugin'
    description: str = 'Base plugin description'
    version: str = '1.0.0'
    def __init__(self):
        self._is_running = False
        self._config = {}
    async def initialize(self):
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as session:
            stmt = select(PluginConfig).where(PluginConfig.plugin_id == self.plugin_id)
            res = await session.execute(stmt)
            cfg_obj = res.scalar_one_or_none()
            if cfg_obj:
                self._is_running = cfg_obj.is_enabled
                try:
                    self._config = json.loads(cfg_obj.config_json)
                except Exception:
                    self._config = {}
    async def save_config(self, new_config: Dict[str, Any], is_enabled: Optional[bool]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.BasePlugin.save_config: Failure: Compilation Error
        self._config.update(new_config)
        if is_enabled is not None:
            self._is_running = is_enabled
        async with async_session_factory() as session:
            stmt = select(PluginConfig).where(PluginConfig.plugin_id == self.plugin_id)
            res = await session.execute(stmt)
            cfg_obj = res.scalar_one_or_none()
            if not cfg_obj:
                cfg_obj = PluginConfig(plugin_id=self.plugin_id, is_enabled=self._is_running, config_json=json.dumps(self._config, ensure_ascii=False))
                session.add(cfg_obj)
            else:
                cfg_obj.is_enabled = self._is_running
                cfg_obj.config_json = json.dumps(self._config, ensure_ascii=False)
            await session.commit()
                return self.get_status()
    def get_config(self) -> Dict[str, Any]:
        return self._config
    def is_enabled(self) -> bool:
        return self._is_running
    def get_status(self) -> Dict[str, Any]:
        return {'plugin_id': self.plugin_id, 'name': self.name, 'description': self.description, 'version': self.version, 'is_enabled': self._is_running, 'config': self._config}
    @abstractmethod
    async def start(self):
        pass
    @abstractmethod
    async def stop(self):
        pass
class PluginRegistry:
    _plugins: Dict[str, BasePlugin] = {}
    @classmethod
    def register(cls, plugin: BasePlugin):
        cls._plugins[plugin.plugin_id] = plugin
        logger.info(f'Plugin registered: {plugin.name} [{plugin.plugin_id}]')
    @classmethod
    def get(cls, plugin_id: str) -> Optional[BasePlugin]:
        return cls._plugins.get(plugin_id)
    @classmethod
    def get_all_statuses(cls) -> List[Dict[str, Any]]:
        return [p.get_status() for p in cls._plugins.values()]
    @classmethod
    async def initialize_all(cls):
        for plugin in cls._plugins.values():
            try:
                await plugin.initialize()
                if plugin.is_enabled():
                    await plugin.start()
            except Exception as e:
                logger.error(f'Failed to initialize plugin {plugin.plugin_id}: {e}')
            else:
                pass