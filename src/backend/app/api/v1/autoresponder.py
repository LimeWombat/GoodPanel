# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/autoresponder.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.models.autoresponder_rule import AutoresponderRule
from app.schemas.autoresponder import AutoresponderRuleCreate, AutoresponderRuleOut, AutoresponderRuleUpdate
router = APIRouter(prefix='/autoresponder', tags=['autoresponder'])
@router.get('/rules', response_model=List[AutoresponderRuleOut])
async def list_rules(db: AsyncSession=Depends(get_db)):
    result = await db.execute(select(AutoresponderRule).order_by(AutoresponderRule.priority.desc()))
    return result.scalars().all()
@router.post('/rules', response_model=AutoresponderRuleOut)
async def create_rule(rule_in: AutoresponderRuleCreate, db: AsyncSession=Depends(get_db)):
    rule = AutoresponderRule(**rule_in.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule
@router.put('/rules/{rule_id}', response_model=AutoresponderRuleOut)
async def update_rule(rule_id: int, rule_in: AutoresponderRuleUpdate, db: AsyncSession=Depends(get_db)):
    rule = await db.get(AutoresponderRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail=tr('Правило не найдено — обновите страницу.'))
    else:
        for field, value in rule_in.model_dump(exclude_unset=True).items():
            setattr(rule, field, value)
        await db.commit()
        await db.refresh(rule)
        return rule
@router.delete('/rules/{rule_id}')
async def delete_rule(rule_id: int, db: AsyncSession=Depends(get_db)):
    rule = await db.get(AutoresponderRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail=tr('Правило не найдено — обновите страницу.'))
    else:
        await db.delete(rule)
        await db.commit()
        return {'message': 'Rule deleted'}