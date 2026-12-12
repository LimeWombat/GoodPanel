# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/db/archive_scope.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from contextvars import ContextVar
from typing import Literal
from sqlalchemy import event, or_, select
from sqlalchemy.orm import Session, with_loader_criteria
Scope = Literal['workers', 'active', 'archived', 'all']
archive_scope: ContextVar[Scope] = ContextVar('archive_scope', default='workers')
def _archived_ids():
    from app.models.marketplace_account import MarketplaceAccount
    t = MarketplaceAccount.__table__
    return select(t.c.id).where(t.c.deleted_at.is_not(None))
def _hide_archived(state) -> None:
    if not state.is_select or state.is_column_load or state.is_relationship_load:
        return None
    else:
        scope = archive_scope.get()
        if scope == 'all':
            return
        else:
            from app.models.chat import ChatConversation
            from app.models.finance_operation import FinanceOperation
            from app.models.marketplace_account import MarketplaceAccount
            from app.models.order import Order
            from app.models.review import Review
            only = scope == 'archived'
            crit = [with_loader_criteria(MarketplaceAccount, MarketplaceAccount.deleted_at.is_not(None) if only else MarketplaceAccount.deleted_at.is_(None), include_aliases=True)]
            if scope in ['active', 'archived']:
                archived = _archived_ids()
                for model, col in [(Order, Order.marketplace_account_id), (ChatConversation, ChatConversation.marketplace_account_id), (FinanceOperation, FinanceOperation.account_id), (Review, Review.account_id)]:
                    expr = col.in_(archived) if only else or_(col.is_(None), col.not_in(archived))
                    crit.append(with_loader_criteria(model, expr, include_aliases=True))
            state.statement = state.statement.options(*crit)
def install() -> None:
    if not event.contains(Session, 'do_orm_execute', _hide_archived):
        event.listen(Session, 'do_orm_execute', _hide_archived)