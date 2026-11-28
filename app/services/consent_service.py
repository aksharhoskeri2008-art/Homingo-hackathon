from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ConsentRecord


async def record_consent(
    db: AsyncSession,
    citizen_id: int,
    purpose: str,
    evidence: Optional[str] = None,
) -> ConsentRecord:
    consent = ConsentRecord(
        citizen_id=citizen_id,
        purpose=purpose,
        evidence=evidence,
    )
    db.add(consent)
    await db.commit()
    await db.refresh(consent)
    return consent


async def has_consent(
    db: AsyncSession,
    citizen_id: int,
    purpose: str,
) -> bool:
    res = await db.execute(
        select(ConsentRecord)
        .where(
            ConsentRecord.citizen_id == citizen_id,
            ConsentRecord.purpose == purpose,
        )
        .limit(1)
    )
    return res.scalars().first() is not None
