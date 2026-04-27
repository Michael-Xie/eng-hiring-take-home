from datetime import timedelta, date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, delete, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.api.utils import has_platform_collision
from app.core.database import get_db
from app.models.post import Post
from app.models.series import Series
from app.schemas.series import SeriesCreate, SeriesUpdate, SeriesResponse, SeriesWithPostsResponse

router = APIRouter(prefix="/series", tags=["series"])

VALID_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def compute_schedule(start_date, frequency: str, interval: int, days_of_week: Optional[str], end_type: str, end_value: int):
    """Return list of datetimes for a series."""
    schedule = []
    current = start_date

    if frequency == "daily":
        delta = timedelta(days=interval)
        if end_type == "count":
            for _ in range(end_value):
                schedule.append(current)
                current += delta
        else:  # until
            until_date = date.fromordinal(end_value)
            while current.date() <= until_date:
                schedule.append(current)
                current += delta

    elif frequency == "weekly":
        if days_of_week:
            selected_days = [d.strip().lower() for d in days_of_week.split(",")]
            day_indices = [VALID_DAYS.index(d) for d in selected_days]
        else:
            day_indices = [start_date.weekday()]

        week_delta = timedelta(weeks=interval)
        week_start = current - timedelta(days=current.weekday())

        if end_type == "count":
            while len(schedule) < end_value:
                for di in sorted(day_indices):
                    candidate = week_start + timedelta(days=di)
                    if candidate.time() != current.time():
                        candidate = candidate.replace(
                            hour=current.hour, minute=current.minute,
                            second=current.second, microsecond=current.microsecond
                        )
                    if candidate >= start_date:
                        schedule.append(candidate)
                        if len(schedule) >= end_value:
                            break
                week_start += week_delta
        else:  # until
            until_date = date.fromordinal(end_value)
            if start_date.date() > until_date:
                return schedule
            while True:
                for di in sorted(day_indices):
                    candidate = week_start + timedelta(days=di)
                    if candidate.time() != current.time():
                        candidate = candidate.replace(
                            hour=current.hour, minute=current.minute,
                            second=current.second, microsecond=current.microsecond
                        )
                    if candidate >= start_date and candidate.date() <= until_date:
                        schedule.append(candidate)
                    elif candidate.date() > until_date:
                        return schedule
                week_start += week_delta
                if week_start.date() > until_date:
                    break

    return schedule


@router.get("", response_model=list[SeriesResponse])
async def list_series(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
    platform: Optional[str] = Query(None),
):
    q = select(Series).where(Series.owner_id == user_id).order_by(Series.created_at.desc())
    if platform:
        q = q.where(Series.platform == platform)
    result = await db.execute(q)
    return list(result.scalars().all())


@router.post("", response_model=SeriesWithPostsResponse, status_code=status.HTTP_201_CREATED)
async def create_series(
    data: SeriesCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    # Build days_of_week string for storage
    dow_str = ",".join(data.days_of_week) if data.days_of_week else None

    schedule = compute_schedule(
        data.start_date,
        data.frequency,
        data.interval,
        dow_str,
        data.end_type,
        data.end_value,
    )

    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No posts could be generated from the given recurrence rule",
        )

    # Pre-check collisions for all generated posts
    for ts in schedule:
        if await has_platform_collision(db, user_id, data.platform, ts):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Collision detected around {ts.isoformat()}",
            )

    series = Series(
        name=data.name,
        description=data.description,
        platform=data.platform,
        start_date=data.start_date,
        frequency=data.frequency,
        interval=data.interval,
        days_of_week=dow_str,
        end_type=data.end_type,
        end_value=data.end_value,
        owner_id=user_id,
    )
    db.add(series)
    await db.flush()  # get series.id

    for idx, ts in enumerate(schedule):
        post = Post(
            title=f"{data.name} — Part {idx + 1}",
            platform=data.platform,
            scheduled_at=ts,
            status="scheduled",
            owner_id=user_id,
            series_id=series.id,
            position=idx,
        )
        db.add(post)

    await db.commit()

    # Eagerly load posts for the response
    result = await db.execute(
        select(Series)
        .where(Series.id == series.id, Series.owner_id == user_id)
        .options(selectinload(Series.posts))
    )
    series = result.scalar_one()
    return series


@router.get("/{series_id}", response_model=SeriesWithPostsResponse)
async def get_series(
    series_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series)
        .where(Series.id == series_id, Series.owner_id == user_id)
        .options(selectinload(Series.posts))
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    return series


@router.patch("/{series_id}", response_model=SeriesResponse)
async def update_series(
    series_id: int,
    data: SeriesUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series).where(Series.id == series_id, Series.owner_id == user_id)
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(series, k, v)
    await db.commit()
    await db.refresh(series)
    return series


@router.delete("/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
    series_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series).where(Series.id == series_id, Series.owner_id == user_id)
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")

    # Delete posts that haven't gone live yet; detach published posts
    await db.execute(
        delete(Post).where(
            Post.series_id == series_id,
            Post.status.in_(["scheduled", "draft", "failed"]),
        )
    )
    await db.execute(
        update(Post)
        .where(Post.series_id == series_id, Post.status == "published")
        .values(series_id=None, position=None)
    )

    await db.delete(series)
    await db.commit()
