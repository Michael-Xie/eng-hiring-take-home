from datetime import timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post


from typing import Optional

async def has_platform_collision(
    db: AsyncSession,
    user_id: int,
    platform: str,
    scheduled_at,
    exclude_post_id: Optional[int] = None,
) -> bool:
    """Return True if another post on the same platform is within 15 minutes."""
    if scheduled_at is None:
        return False

    window = timedelta(minutes=15)
    lower = scheduled_at - window
    upper = scheduled_at + window

    q = select(Post).where(
        Post.owner_id == user_id,
        Post.platform == platform,
        Post.scheduled_at.is_not(None),
        and_(Post.scheduled_at >= lower, Post.scheduled_at <= upper),
    )
    if exclude_post_id:
        q = q.where(Post.id != exclude_post_id)

    result = await db.execute(q)
    return result.scalar_one_or_none() is not None
