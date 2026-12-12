# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/quick_jobs.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, Optional
from app.core.background import spawn
MAX_JOBS = 50
PREVIEW_TTL_SECONDS = 1800
Progress = Callable[[int, int, str], None]
@dataclass
class Job:
    id: str
    account_id: int
    kind: str
    category: Optional[str]
    dry_run: bool
    status: str = 'running'
    done: int = 0
    total: int = 0
    note: str = ''
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    def as_dict(self) -> Dict[str, Any]:
        return {'job_id': self.id, 'account_id': self.account_id, 'kind': self.kind, 'category': self.category, 'dry_run': self.dry_run, 'status': self.status, 'done': self.done, 'total': self.total, 'note': self.note, 'result': self.result, 'error': self.error}
_JOBS: Dict[str, Job] = {}
def get(job_id: str) -> Optional[Job]:
    return _JOBS.get(job_id)
def running_for(account_id: int) -> Optional[Job]:
    return next((j for j in _JOBS.values() if j.account_id == account_id and j.status == 'running'), None)
def valid_preview(job_id: Optional[str], account_id: int, kind: str, category: Optional[str]) -> bool:
    job = _JOBS.get(job_id or '')
    return bool(job and job.dry_run and (job.status == 'done') and (job.account_id == account_id) and (job.kind == kind) and (job.category == category) and (job.finished_at is not None) and (time.time() - job.finished_at <= PREVIEW_TTL_SECONDS))
def start(account_id: int, kind: str, category: Optional[str], dry_run: bool, work: Callable[[Progress], Awaitable[Dict[str, Any]]]) -> Job:
    job = Job(uuid.uuid4().hex[:12], account_id, kind, category, dry_run)
    _JOBS[job.id] = job
    for old in sorted(_JOBS.values(), key=lambda j: j.started_at)[:max(0, len(_JOBS) - MAX_JOBS)]:
        if old.status != 'running':
            _JOBS.pop(old.id, None)
    def progress(done: int, total: int, note: str='') -> None:
        job.done, job.total = (done, total)
        if note:
            job.note = note
    async def runner() -> None:
        # irreducible cflow, using cdg fallback
        try:
            job.result = await work(progress)
            job.status = 'done'
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f'[QuickJob {job.id}] {kind} failed: {e}', exc_info=True)
            job.error = str(e) or type(e).__name__
            job.status = 'error'
        finally:
            job.finished_at = time.time()
    spawn(runner(), name=f'quick_job_{job.id}')
    return job