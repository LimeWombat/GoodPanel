# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/db/migrations.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from pathlib import Path
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.script.revision import RevisionError
from alembic.util import CommandError
from app.core.config import settings
logger = logging.getLogger(__name__)
ALEMBIC_DIR = Path(__file__).resolve().parents[2] / 'alembic'
def _sync_url() -> str:
    return settings.DATABASE_URL.replace('+aiosqlite', '').replace('+asyncpg', '')
def _revisions_newer_than_code(cfg: Config) -> list[str]:
    engine = sa.create_engine(_sync_url())
    try:
        with engine.connect() as conn:
            stored = [str(r[0]) for r in conn.execute(sa.text('SELECT version_num FROM alembic_version'))]
    finally:
        engine.dispose()
    script = ScriptDirectory.from_config(cfg)
    unknown = []
    for rev in stored:
        try:
            known = script.get_revision(rev) is not None
        except (CommandError, RevisionError):
            known = False
        if not known:
            unknown.append(rev)
    return unknown
def upgrade_to_head() -> None:
    # ***<module>.upgrade_to_head: Failure: Different control flow
    engine = sa.create_engine(_sync_url())
    try:
        tables = set(sa.inspect(engine).get_table_names())
    except:
        pass
    engine.dispose()
    if tables and 'alembic_version' not in tables:
        raise RuntimeError('The database has tables but no alembic_version: it was built without migrations. Check a copy with `alembic check`, then run `alembic stamp head` (docs/QUALITY_GUARDRAILS.md, item 12).')
    else:
        cfg = Config()
        cfg.set_main_option('script_location', str(ALEMBIC_DIR))
        unknown = _revisions_newer_than_code(cfg) if 'alembic_version' in tables else []
        if unknown:
            logger.warning('The database is at revision %s that this code does not know (rolled back?): schema upgrade skipped', ', '.join(unknown))
        else:
            command.upgrade(cfg, 'head')
            logger.info('Database schema is at the latest Alembic revision')