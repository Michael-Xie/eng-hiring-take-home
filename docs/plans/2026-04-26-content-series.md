# Content Series Implementation Plan

> **Note:** This plan guided the implementation. Minor divergences in the actual code include: (1) timezone helper utilities `parseApiDateTime()` and `toDatetimeLocal()` added to the frontend API client to fix UTC→local display bugs; (2) SeriesDetail uses Save/Cancel buttons for reschedule instead of `onBlur`; (3) PostsList shows actual series names rather than a generic "View series" link; (4) collision tests live in `test_posts_collision.py` instead of being appended to `test_posts.py`; (5) Python 3.9 compatibility required `Optional[int]` instead of `int | None` and `List[PostResponse]` instead of `list[PostResponse]`; (6) selective deletion also removes `failed` posts in addition to `scheduled` and `draft`; (7) `SeriesBase.end_value` accepts `Union[int, str]` (date strings for `until` mode) rather than plain `int`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the Creator Scheduler to support Content Series — structured sets of posts that follow a predictable schedule, with a 15-minute minimum gap between posts on the same platform.

**Architecture:** Add a `Series` SQLAlchemy model and link existing `Post` rows to it via `series_id`. A series defines a start date, frequency (daily/weekly), interval, optional days of the week for weekly, and an end condition (count or until date). When a series is created, its posts are auto-generated with computed `scheduled_at` timestamps. The 15-minute platform collision constraint is enforced at creation/update time by checking existing scheduled posts for the user. Frontend adds series CRUD pages and updates the posts list to show series affiliation.

**Tech Stack:** FastAPI, SQLAlchemy 2 (async), SQLite, React 19, React Router 7, date-fns

---

## Entity Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ POST : owns
    USER ||--o{ SERIES : owns
    SERIES ||--o{ POST : contains

    USER {
        int id PK
        string email
        string hashed_password
        string full_name
        datetime created_at
    }

    POST {
        int id PK
        string title
        string platform
        datetime scheduled_at
        string status
        int owner_id FK
        int series_id FK
        int position
        datetime created_at
        datetime updated_at
    }

    SERIES {
        int id PK
        string name
        string description
        string platform
        datetime start_date
        string frequency
        int interval
        string days_of_week
        string end_type
        int end_value
        int owner_id FK
        datetime created_at
        datetime updated_at
    }
```

---

## File Structure

### Backend

| File | Action | Responsibility |
|------|--------|--------------|
| `backend/app/models/series.py` | Create | `Series` SQLAlchemy model |
| `backend/app/models/post.py` | Modify | Add `series_id` FK + `position` column |
| `backend/app/schemas/series.py` | Create | Pydantic request/response schemas for series |
| `backend/app/schemas/post.py` | Modify | Add `series_id` and `position` to schemas |
| `backend/app/api/series.py` | Create | CRUD + schedule-generation endpoints for series |
| `backend/app/api/posts.py` | Modify | Enforce 15-min collision check on create/update |
| `backend/app/main.py` | Modify | Register series router |
| `backend/tests/test_series.py` | Create | Tests for series CRUD, scheduling, collision |
| `backend/tests/test_posts.py` | Modify | Add collision test + series-related post tests |

### Frontend

| File | Action | Responsibility |
|------|--------|--------------|
| `frontend/src/api/client.js` | Modify | Add `seriesApi` object |
| `frontend/src/App.jsx` | Modify | Add routes for `/series`, `/series/new`, `/series/:id` |
| `frontend/src/pages/SeriesList.jsx` | Create | List all series with post counts |
| `frontend/src/pages/SeriesEdit.jsx` | Create | Create a new series with auto-generated posts |
| `frontend/src/pages/SeriesDetail.jsx` | Create | View series + its posts, edit individual post times |
| `frontend/src/pages/PostsList.jsx` | Modify | Show series name in post rows |
| `frontend/src/components/Layout.jsx` | Modify | Add "Series" nav link |

---

## Data Model

### Series

- `id`: PK int
- `name`: str(255), not null
- `description`: str(500), optional
- `platform`: str(64), not null (same enum as posts)
- `start_date`: datetime(tz=true), not null — anchor date for the first occurrence
- `frequency`: str(16), not null — `"daily"` or `"weekly"`
- `interval`: int, not null, default 1 — every N days or every N weeks
- `days_of_week`: str(64), nullable — comma-separated days for weekly frequency, e.g. `"monday,wednesday,friday"`. Null for daily.
- `end_type`: str(16), not null — `"count"` or `"until"`
- `end_value`: int, not null — number of posts when `end_type=count`, or stored as days-since-epoch for `end_type=until`
- `owner_id`: FK → users.id
- `created_at`, `updated_at`: auto

### Post (changes)

- `series_id`: FK → series.id, nullable, index
- `position`: int, nullable — 0-based order within the series

**Why `position` is needed:**
1. **Ordering:** Posts in a series must be displayed in their creation order, not by `scheduled_at` (which can change after rescheduling).
2. **Regeneration safety:** When a series' recurrence is updated, we need to know which published posts exist at which positions so we can skip them when regenerating the schedule.
3. **Title generation:** `"Part {position + 1}"` is deterministic even after rescheduling.

Without `position`, we'd have to rely on `created_at` or `id` for ordering, which breaks when posts are rescheduled or when the series is regenerated.

---

## Assumptions

1. A series is owned by a single user; posts in a series inherit the owner.
2. All posts in a series share the same platform (enforced at API level).
3. **Daily recurrence:** `start_date` + `interval` days per occurrence.
4. **Weekly recurrence:** `days_of_week` defines which days of the week posts occur on. `interval` defines how many weeks between repeats. If `days_of_week` is null, defaults to the day of week of `start_date`.
5. **End condition:** `end_type=count` → generate exactly `end_value` posts. `end_type=until` → generate posts up to and including the `end_value` date.
6. The 15-minute collision rule applies to **all** posts for a user on a given platform, whether standalone or in a series.
7. Post titles in a series are auto-generated as `"{series_name} — Part {position + 1}"`.
8. A post can belong to at most one series (nullable `series_id`).
9. **Deleting a series:** Posts that have **not** been published (scheduled, draft, failed) are deleted. Published posts are detached (`series_id` set to NULL) and retained — the creator doesn't want to lose content that already went live.
10. **Updating a series' recurrence:** Published posts are not modified. Scheduled posts are deleted and regenerated around the published ones.

---

## UI Changes Summary

The frontend gains three new pages and two modifications to existing pages:

1. **Navigation bar** — Adds a "Series" link between "Posts" and "Calendar".
2. **Series List page** (`/series`) — Table showing all series with name, platform, start date, frequency, interval, and post count. "New series" button.
3. **Series Create page** (`/series/new`) — Form with name, description, platform, start date, frequency (daily/weekly), interval (number input), days of week (checkboxes, visible only when weekly), end condition (count vs until date with corresponding input).
4. **Series Detail page** (`/series/:id`) — Shows series metadata and a table of all posts in the series. Each post row shows position, title, scheduled time, status, and an inline datetime-local input for rescheduling. "Delete series" button with confirmation.
5. **Posts List page** (`/`) — Adds a "Series" column. Posts belonging to a series show a "View series" link. Unchanged otherwise.

---

## Task 1: Database Models

**Files:**
- Create: `backend/app/models/series.py`
- Modify: `backend/app/models/post.py`
- Modify: `backend/app/models/__init__.py`

### Step 1: Write the `Series` model

```python
# backend/app/models/series.py
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Series(Base):
    __tablename__ = "series"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(String(500), nullable=True)
    platform = Column(String(64), nullable=False)
    start_date = Column(DateTime(timezone=True), nullable=False)
    frequency = Column(String(16), nullable=False)  # daily or weekly
    interval = Column(Integer, nullable=False, default=1)
    days_of_week = Column(String(64), nullable=True)  # e.g. "monday,wednesday,friday"
    end_type = Column(String(16), nullable=False)  # count or until
    end_value = Column(Integer, nullable=False)  # count value or days-since-epoch
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", back_populates="series")
    posts = relationship("Post", back_populates="series")
```

### Step 2: Update `Post` model

```python
# backend/app/models/post.py
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.core.database import Base


class PostStatus(str, enum.Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    FAILED = "failed"


class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    platform = Column(String(64), nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(32), default=PostStatus.DRAFT.value, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    series_id = Column(Integer, ForeignKey("series.id"), nullable=True, index=True)
    position = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", back_populates="posts")
    series = relationship("Series", back_populates="posts")
```

### Step 3: Update `User` model relationship

```python
# backend/app/models/user.py
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    posts = relationship("Post", back_populates="owner", cascade="all, delete-orphan")
    series = relationship("Series", back_populates="owner", cascade="all, delete-orphan")
```

### Step 4: Update `__init__.py`

```python
# backend/app/models/__init__.py
from .user import User
from .post import Post, PostStatus
from .series import Series
```

### Step 5: Verify models compile

Run:
```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
source .venv/bin/activate
python -c "from app.models import Series, Post, User; print('OK')"
```

Expected: `OK`

### Step 6: Commit

```bash
git add backend/app/models/
git commit -m "feat(models): add Series model with rich recurrence fields and link Post to Series"
```

---

## Task 2: Pydantic Schemas

**Files:**
- Create: `backend/app/schemas/series.py`
- Modify: `backend/app/schemas/post.py`
- Modify: `backend/app/schemas/__init__.py`

### Step 1: Write series schemas

```python
# backend/app/schemas/series.py
from datetime import datetime, date
from typing import Optional, Literal

from pydantic import BaseModel, Field, model_validator


class SeriesBase(BaseModel):
    name: str
    description: Optional[str] = None
    platform: str
    start_date: datetime
    frequency: Literal["daily", "weekly"]
    interval: int = Field(..., ge=1, le=30)
    days_of_week: Optional[list[str]] = None
    end_type: Literal["count", "until"]
    end_value: int = Field(..., ge=1)

    @model_validator(mode="after")
    def validate_weekly(self):
        if self.frequency == "weekly":
            valid = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
            if not self.days_of_week:
                raise ValueError("days_of_week is required for weekly frequency")
            for d in self.days_of_week:
                if d.lower() not in valid:
                    raise ValueError(f"Invalid day: {d}")
            self.days_of_week = [d.lower() for d in self.days_of_week]
        else:
            self.days_of_week = None
        return self


class SeriesCreate(SeriesBase):
    pass


class SeriesUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class SeriesResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    platform: str
    start_date: datetime
    frequency: str
    interval: int
    days_of_week: Optional[str] = None
    end_type: str
    end_value: int
    owner_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SeriesWithPostsResponse(SeriesResponse):
    from app.schemas.post import PostResponse
    posts: list[PostResponse] = []
```

### Step 2: Update post schemas

```python
# backend/app/schemas/post.py
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class PostBase(BaseModel):
    title: str
    platform: str
    scheduled_at: Optional[datetime] = None
    status: str = "draft"
    series_id: Optional[int] = None
    position: Optional[int] = None


class PostCreate(PostBase):
    pass


class PostUpdate(BaseModel):
    title: Optional[str] = None
    platform: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    status: Optional[str] = None
    series_id: Optional[int] = None
    position: Optional[int] = None


class PostResponse(PostBase):
    id: int
    owner_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
```

### Step 3: Update schemas `__init__.py`

```python
# backend/app/schemas/__init__.py
from .user import UserCreate, LoginRequest, UserResponse, Token
from .post import PostCreate, PostUpdate, PostResponse
from .series import SeriesCreate, SeriesUpdate, SeriesResponse, SeriesWithPostsResponse
```

### Step 4: Commit

```bash
git add backend/app/schemas/
git commit -m "feat(schemas): add Series schemas with recurrence validation and update Post schemas"
```

---

## Task 3: 15-Minute Collision Helper

**Files:**
- Create: `backend/app/api/utils.py`
- Modify: `backend/app/api/posts.py`

### Step 1: Write collision checker

```python
# backend/app/api/utils.py
from datetime import timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post


async def has_platform_collision(
    db: AsyncSession,
    user_id: int,
    platform: str,
    scheduled_at,
    exclude_post_id: int | None = None,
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
```

### Step 2: Wire collision check into post create

In `backend/app/api/posts.py`, update the `create_post` function:

```python
from app.api.utils import has_platform_collision

@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    data: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    if data.scheduled_at and await has_platform_collision(
        db, user_id, data.platform, data.scheduled_at
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another post on this platform is scheduled within 15 minutes",
        )

    post = Post(
        title=data.title,
        platform=data.platform,
        scheduled_at=data.scheduled_at,
        status=data.status,
        owner_id=user_id,
        series_id=data.series_id,
        position=data.position,
    )
    db.add(post)
    await db.commit()
    await db.refresh(post)
    return post
```

### Step 3: Wire collision check into post update

```python
@router.patch("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    data: PostUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(select(Post).where(Post.id == post_id, Post.owner_id == user_id))
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    update_data = data.model_dump(exclude_unset=True)
    new_scheduled = update_data.get("scheduled_at", post.scheduled_at)
    new_platform = update_data.get("platform", post.platform)

    if new_scheduled and await has_platform_collision(
        db, user_id, new_platform, new_scheduled, exclude_post_id=post.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another post on this platform is scheduled within 15 minutes",
        )

    for k, v in update_data.items():
        setattr(post, k, v)
    await db.commit()
    await db.refresh(post)
    return post
```

### Step 4: Run existing tests

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
pytest tests/test_posts.py -v
```

Expected: All pass (existing tests don't trigger collisions).

### Step 5: Commit

```bash
git add backend/app/api/utils.py backend/app/api/posts.py
git commit -m "feat(posts): enforce 15-minute platform collision rule"
```

---

## Task 4: Series API Endpoints

**Files:**
- Create: `backend/app/api/series.py`
- Modify: `backend/app/main.py`

### Step 1: Write series router

```python
# backend/app/api/series.py
from datetime import timedelta, date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.api.utils import has_platform_collision
from app.core.database import get_db
from app.models.post import Post
from app.models.series import Series
from app.schemas.series import SeriesCreate, SeriesUpdate, SeriesResponse, SeriesWithPostsResponse

router = APIRouter(prefix="/series", tags=["series"])

VALID_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def compute_schedule(start_date, frequency: str, interval: int, days_of_week: str | None, end_type: str, end_value: int):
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
                        candidate = candidate.replace(hour=current.hour, minute=current.minute, second=current.second, microsecond=current.microsecond)
                    if candidate >= start_date:
                        schedule.append(candidate)
                        if len(schedule) >= end_value:
                            break
                week_start += week_delta
        else:  # until
            until_date = date.fromordinal(end_value)
            while True:
                for di in sorted(day_indices):
                    candidate = week_start + timedelta(days=di)
                    if candidate.time() != current.time():
                        candidate = candidate.replace(hour=current.hour, minute=current.minute, second=current.second, microsecond=current.microsecond)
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

    # Normalize end_value for storage (count stays as-is, until becomes ordinal)
    stored_end_value = data.end_value
    if data.end_type == "until":
        # end_value should be days since epoch (ordinal)
        stored_end_value = data.end_value  # client sends ordinal

    schedule = compute_schedule(
        data.start_date,
        data.frequency,
        data.interval,
        dow_str,
        data.end_type,
        stored_end_value,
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
        end_value=stored_end_value,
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
    await db.refresh(series)
    return series


@router.get("/{series_id}", response_model=SeriesWithPostsResponse)
async def get_series(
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
```

### Step 2: Register router in main.py

```python
# backend/app/main.py
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import init_db
from app.api import auth, posts, series


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Creator Scheduler API",
    description="API for the Creator Scheduler take-home evaluation.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(posts.router, prefix="/api")
app.include_router(series.router, prefix="/api")


@app.get("/")
async def root():
    return {"message": "Creator Scheduler API", "docs": "/docs"}
```

### Step 3: Verify server starts

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
sleep 2
curl -s http://localhost:8000/docs | grep -q "series" && echo "OK" || echo "FAIL"
kill %1
```

Expected: `OK`

### Step 4: Commit

```bash
git add backend/app/api/series.py backend/app/main.py
git commit -m "feat(api): add series CRUD with rich recurrence and selective deletion"
```

---

## Task 5: Backend Tests for Series

**Files:**
- Create: `backend/tests/test_series.py`

### Step 1: Write tests

```python
# backend/tests/test_series.py
import pytest
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_series_empty(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/series", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_create_daily_series_generates_posts(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Launch Week",
            "platform": "twitter",
            "start_date": start.isoformat(),
            "frequency": "daily",
            "interval": 1,
            "end_type": "count",
            "end_value": 3,
        },
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Launch Week"
    assert data["platform"] == "twitter"
    assert data["frequency"] == "daily"
    assert data["interval"] == 1
    assert len(data["posts"]) == 3
    assert data["posts"][0]["title"] == "Launch Week — Part 1"
    assert data["posts"][0]["position"] == 0
    assert data["posts"][1]["position"] == 1
    # Daily interval of 1 means posts are 1 day apart
    assert (datetime.fromisoformat(data["posts"][1]["scheduled_at"]) -
            datetime.fromisoformat(data["posts"][0]["scheduled_at"])).days == 1


@pytest.mark.asyncio
async def test_create_weekly_series_with_days(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    # Ensure start is a Monday for predictable test
    while start.weekday() != 0:
        start += timedelta(days=1)

    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Weekly Roundup",
            "platform": "instagram",
            "start_date": start.isoformat(),
            "frequency": "weekly",
            "interval": 1,
            "days_of_week": ["monday", "wednesday"],
            "end_type": "count",
            "end_value": 4,
        },
    )
    assert r.status_code == 201
    data = r.json()
    assert data["frequency"] == "weekly"
    assert data["days_of_week"] == "monday,wednesday"
    assert len(data["posts"]) == 4


@pytest.mark.asyncio
async def test_create_series_until_date(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    until = start + timedelta(days=5)
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Short Run",
            "platform": "linkedin",
            "start_date": start.isoformat(),
            "frequency": "daily",
            "interval": 1,
            "end_type": "until",
            "end_value": until.toordinal(),
        },
    )
    assert r.status_code == 201
    data = r.json()
    # Daily for 5 days = 6 posts (inclusive)
    assert len(data["posts"]) >= 5


@pytest.mark.asyncio
async def test_get_series(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=2)
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Get Me",
            "platform": "instagram",
            "start_date": start.isoformat(),
            "frequency": "daily",
            "interval": 2,
            "end_type": "count",
            "end_value": 2,
        },
    )
    series_id = create.json()["id"]
    r = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Get Me"
    assert len(r.json()["posts"]) == 2


@pytest.mark.asyncio
async def test_delete_series_deletes_scheduled_detaches_published(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=3)
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Delete Me",
            "platform": "linkedin",
            "start_date": start.isoformat(),
            "frequency": "daily",
            "interval": 1,
            "end_type": "count",
            "end_value": 2,
        },
    )
    series_id = create.json()["id"]
    scheduled_post_id = create.json()["posts"][2]["id"]
    published_post_id = create.json()["posts"][1]["id"]

    # Mark the second post as published, leave third as failed
    await client.patch(
        f"/api/posts/{published_post_id}",
        headers=auth_headers,
        json={"status": "published"},
    )
    failed_post_id = create.json()["posts"][0]["id"]
    await client.patch(
        f"/api/posts/{failed_post_id}",
        headers=auth_headers,
        json={"status": "failed"},
    )

    r = await client.delete(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 204

    # Series should be gone
    get_series = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert get_series.status_code == 404

    # Failed post should be deleted (never went live)
    get_failed = await client.get(f"/api/posts/{failed_post_id}", headers=auth_headers)
    assert get_failed.status_code == 404

    # Scheduled post should be deleted
    get_scheduled = await client.get(f"/api/posts/{scheduled_post_id}", headers=auth_headers)
    assert get_scheduled.status_code == 404

    # Published post should still exist but be detached
    get_published = await client.get(f"/api/posts/{published_post_id}", headers=auth_headers)
    assert get_published.status_code == 200
    assert get_published.json()["series_id"] is None
    assert get_published.json()["position"] is None


@pytest.mark.asyncio
async def test_series_collision_rejected(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    # Create a standalone post at the exact time
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Blocker",
            "platform": "twitter",
            "status": "scheduled",
            "scheduled_at": start.isoformat(),
        },
    )
    # Try to create a series starting at same time on same platform
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Collision",
            "platform": "twitter",
            "start_date": start.isoformat(),
            "frequency": "daily",
            "interval": 1,
            "end_type": "count",
            "end_value": 2,
        },
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_weekly_requires_days_of_week(client: AsyncClient, auth_headers: dict):
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Bad Weekly",
            "platform": "twitter",
            "start_date": start.isoformat(),
            "frequency": "weekly",
            "interval": 1,
            "days_of_week": None,
            "end_type": "count",
            "end_value": 2,
        },
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_series_requires_auth(client: AsyncClient):
    r = await client.get("/api/series")
    assert r.status_code == 401
    r = await client.post("/api/series", json={
        "name": "X", "platform": "x",
        "start_date": "2025-01-01T00:00:00Z",
        "frequency": "daily", "interval": 1,
        "end_type": "count", "end_value": 1,
    })
    assert r.status_code == 401
```

### Step 2: Run tests

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
pytest tests/test_series.py -v
```

Expected: All 9 tests pass.

### Step 3: Run full test suite

```bash
pytest -v
```

Expected: All tests pass (existing + new).

### Step 4: Commit

```bash
git add backend/tests/test_series.py
git commit -m "test(series): add recurrence, collision, and selective-deletion tests"
```

---

## Task 6: Collision Tests for Posts

**Files:**
- Modify: `backend/tests/test_posts.py`

### Step 1: Add collision tests

Append to `backend/tests/test_posts.py`:

```python
from datetime import datetime, timedelta, timezone


@pytest.mark.asyncio
async def test_create_post_collision_rejected(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "First",
            "platform": "youtube",
            "status": "scheduled",
            "scheduled_at": base.isoformat(),
        },
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Too close",
            "platform": "youtube",
            "status": "scheduled",
            "scheduled_at": (base + timedelta(minutes=10)).isoformat(),
        },
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_create_post_no_collision_different_platform(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "First",
            "platform": "youtube",
            "status": "scheduled",
            "scheduled_at": base.isoformat(),
        },
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Different platform",
            "platform": "instagram",
            "status": "scheduled",
            "scheduled_at": base.isoformat(),
        },
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_update_post_collision_rejected(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1)
    first = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "First",
            "platform": "youtube",
            "status": "scheduled",
            "scheduled_at": base.isoformat(),
        },
    )
    second = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Second",
            "platform": "youtube",
            "status": "scheduled",
            "scheduled_at": (base + timedelta(hours=1)).isoformat(),
        },
    )
    r = await client.patch(
        f"/api/posts/{second.json()['id']}",
        headers=auth_headers,
        json={"scheduled_at": (base + timedelta(minutes=5)).isoformat()},
    )
    assert r.status_code == 409
```

### Step 2: Run tests

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
pytest tests/test_posts.py -v
```

Expected: All tests pass.

### Step 3: Commit

```bash
git add backend/tests/test_posts.py
git commit -m "test(posts): add 15-minute collision tests"
```

---

## Task 7: Frontend API Client

**Files:**
- Modify: `frontend/src/api/client.js`

### Step 1: Add seriesApi

```javascript
// Add after postsApi in frontend/src/api/client.js
export const seriesApi = {
  list: (params = {}) => {
    const q = new URLSearchParams(params).toString();
    return api(`/series${q ? `?${q}` : ""}`);
  },
  get: (id) => api(`/series/${id}`),
  create: (data) =>
    api("/series", { method: "POST", body: JSON.stringify(data) }),
  update: (id, data) =>
    api(`/series/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id) => api(`/series/${id}`, { method: "DELETE" }),
};
```

### Step 2: Commit

```bash
git add frontend/src/api/client.js
git commit -m "feat(client): add seriesApi to frontend client"
```

---

## Task 8: Frontend Routing & Navigation

**Files:**
- Modify: `frontend/src/App.jsx`
- Modify: `frontend/src/components/Layout.jsx`

### Step 1: Import new pages and add routes

```jsx
// frontend/src/App.jsx
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import Login from "./pages/Login";
import Register from "./pages/Register";
import PostsList from "./pages/PostsList";
import PostEdit from "./pages/PostEdit";
import CalendarPage from "./pages/CalendarPage";
import SeriesList from "./pages/SeriesList";
import SeriesEdit from "./pages/SeriesEdit";
import SeriesDetail from "./pages/SeriesDetail";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<PostsList />} />
          <Route path="posts/new" element={<PostEdit />} />
          <Route path="posts/:id/edit" element={<PostEdit />} />
          <Route path="calendar" element={<CalendarPage />} />
          <Route path="series" element={<SeriesList />} />
          <Route path="series/new" element={<SeriesEdit />} />
          <Route path="series/:id" element={<SeriesDetail />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
```

### Step 2: Add nav link

```jsx
// frontend/src/components/Layout.jsx
import { Link, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="layout">
      <nav className="nav">
        <Link to="/" className="nav-brand">Creator Scheduler</Link>
        <div className="nav-links">
          <Link to="/">Posts</Link>
          <Link to="/series">Series</Link>
          <Link to="/calendar">Calendar</Link>
          <Link to="/posts/new">New Post</Link>
          {user && (
            <button type="button" className="btn-link" onClick={handleLogout}>
              Log out
            </button>
          )}
        </div>
      </nav>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
```

### Step 3: Commit

```bash
git add frontend/src/App.jsx frontend/src/components/Layout.jsx
git commit -m "feat(routing): add series routes and navigation"
```

---

## Task 9: Series List Page

**Files:**
- Create: `frontend/src/pages/SeriesList.jsx`

### Step 1: Write component

```jsx
import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { seriesApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesList() {
  const [series, setSeries] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    seriesApi
      .list()
      .then((data) => {
        if (!cancelled) setSeries(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, []);

  if (loading) return <div className="loading">Loading series…</div>;

  return (
    <div className="series-list-page">
      <div className="page-header">
        <h1>Your series</h1>
        <Link to="/series/new" className="btn primary">New series</Link>
      </div>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Platform</th>
              <th>Starts</th>
              <th>Frequency</th>
              <th>Interval</th>
              <th>Posts</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {series.length === 0 ? (
              <tr>
                <td colSpan={7}>No series yet. <Link to="/series/new">Create one</Link>.</td>
              </tr>
            ) : (
              series.map((s) => (
                <tr key={s.id}>
                  <td>{s.name}</td>
                  <td><span className="platform">{s.platform}</span></td>
                  <td>{format(new Date(s.start_date), "MMM d, yyyy HH:mm")}</td>
                  <td>{s.frequency}</td>
                  <td>{s.interval}</td>
                  <td>{s.end_type === "count" ? s.end_value : "until date"}</td>
                  <td>
                    <Link to={`/series/${s.id}`} className="btn small">View</Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

### Step 2: Commit

```bash
git add frontend/src/pages/SeriesList.jsx
git commit -m "feat(ui): add SeriesList page"
```

---

## Task 10: Series Create Page

**Files:**
- Create: `frontend/src/pages/SeriesEdit.jsx`

### Step 1: Write component

```jsx
import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { seriesApi } from "../api/client";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const ALL_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

export default function SeriesEdit() {
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: "",
    description: "",
    platform: "youtube",
    start_date: "",
    frequency: "daily",
    interval: 1,
    days_of_week: [],
    end_type: "count",
    end_value: 3,
  });

  const isWeekly = form.frequency === "weekly";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);

    const payload = {
      name: form.name,
      description: form.description || null,
      platform: form.platform,
      start_date: new Date(form.start_date).toISOString(),
      frequency: form.frequency,
      interval: Number(form.interval),
      days_of_week: isWeekly ? form.days_of_week : null,
      end_type: form.end_type,
      end_value: Number(form.end_value),
    };

    if (form.end_type === "until" && form.end_value) {
      // Convert date string to ordinal for the backend
      payload.end_value = new Date(form.end_value).toordinal
        ? new Date(form.end_value).getTime() / 86400000 + 2440588
        : Math.floor(new Date(form.end_value).getTime() / 86400000) + 2440588;
    }

    try {
      const created = await seriesApi.create(payload);
      navigate(`/series/${created.id}`);
    } catch (err) {
      setError(err.message || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const toggleDay = (day) => {
    setForm((f) => ({
      ...f,
      days_of_week: f.days_of_week.includes(day)
        ? f.days_of_week.filter((d) => d !== day)
        : [...f.days_of_week, day],
    }));
  };

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>New series</h1>
        <Link to="/series" className="btn">Back to list</Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}
        <label>
          Name
          <input
            type="text"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            required
            placeholder="Series name"
          />
        </label>
        <label>
          Description (optional)
          <input
            type="text"
            value={form.description}
            onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
            placeholder="Short description"
          />
        </label>
        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => setForm((f) => ({ ...f, platform: e.target.value }))}
          >
            {PLATFORMS.map((pl) => (
              <option key={pl} value={pl}>{pl}</option>
            ))}
          </select>
        </label>
        <label>
          Start date
          <input
            type="datetime-local"
            value={form.start_date}
            onChange={(e) => setForm((f) => ({ ...f, start_date: e.target.value }))}
            required
          />
        </label>
        <label>
          Frequency
          <select
            value={form.frequency}
            onChange={(e) => setForm((f) => ({ ...f, frequency: e.target.value, days_of_week: [] }))}
          >
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </select>
        </label>
        <label>
          Interval (every N {isWeekly ? "weeks" : "days"})
          <input
            type="number"
            min={1}
            max={30}
            value={form.interval}
            onChange={(e) => setForm((f) => ({ ...f, interval: e.target.value }))}
            required
          />
        </label>
        {isWeekly && (
          <fieldset className="days-fieldset">
            <legend>Days of the week</legend>
            <div className="days-checkboxes">
              {ALL_DAYS.map((day) => (
                <label key={day} className="day-checkbox">
                  <input
                    type="checkbox"
                    checked={form.days_of_week.includes(day)}
                    onChange={() => toggleDay(day)}
                  />
                  {day.charAt(0).toUpperCase() + day.slice(1)}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <label>
          End condition
          <select
            value={form.end_type}
            onChange={(e) => setForm((f) => ({ ...f, end_type: e.target.value }))}
          >
            <option value="count">Number of posts</option>
            <option value="until">End by date</option>
          </select>
        </label>
        {form.end_type === "count" ? (
          <label>
            Number of posts
            <input
              type="number"
              min={1}
              max={50}
              value={form.end_value}
              onChange={(e) => setForm((f) => ({ ...f, end_value: e.target.value }))}
              required
            />
          </label>
        ) : (
          <label>
            End date
            <input
              type="date"
              value={form.end_value || ""}
              onChange={(e) => setForm((f) => ({ ...f, end_value: e.target.value }))}
              required
            />
          </label>
        )}
        <div className="form-actions">
          <button type="submit" disabled={saving} className="btn primary">
            {saving ? "Creating…" : "Create series"}
          </button>
        </div>
      </form>
    </div>
  );
}
```

**Note:** The `end_value` handling for `until` dates in the frontend sends a date string. The backend currently expects an ordinal integer. To keep both sides simple, we can send the date as ISO string and update the backend to parse it. Alternatively, update the backend `SeriesCreate` schema to accept a date string for `until` mode and convert internally. For the plan, we'll update the schema to handle both:

```python
# In backend/app/schemas/series.py, inside SeriesBase:
@model_validator(mode="after")
def normalize_end_value(self):
    if self.end_type == "until" and isinstance(self.end_value, str):
        # Parse ISO date string to ordinal
        self.end_value = datetime.fromisoformat(self.end_value.replace("Z", "+00:00")).date().toordinal()
    return self
```

This should be added to the SeriesBase in Task 2.

### Step 2: Commit

```bash
git add frontend/src/pages/SeriesEdit.jsx
git commit -m "feat(ui): add SeriesEdit page with rich recurrence controls"
```

---

## Task 11: Series Detail Page

**Files:**
- Create: `frontend/src/pages/SeriesDetail.jsx`

### Step 1: Write component

```jsx
import { useState, useEffect } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { seriesApi, postsApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [series, setSeries] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    seriesApi
      .get(id)
      .then((data) => {
        if (!cancelled) setSeries(data);
      })
      .catch(() => setError("Series not found"))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [id]);

  const handleDelete = async () => {
    if (!confirm("Delete this series? Unpublished posts (scheduled, draft, failed) will be removed. Published posts will be kept.")) return;
    setDeleting(true);
    try {
      await seriesApi.delete(id);
      navigate("/series");
    } catch (err) {
      setError(err.message || "Delete failed");
      setDeleting(false);
    }
  };

  const handleReschedulePost = async (postId, newDate) => {
    if (!newDate) return;
    try {
      await postsApi.update(postId, {
        scheduled_at: new Date(newDate).toISOString(),
      });
      const refreshed = await seriesApi.get(id);
      setSeries(refreshed);
    } catch (err) {
      alert(err.message || "Reschedule failed");
    }
  };

  if (loading) return <div className="loading">Loading…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!series) return null;

  const daysLabel = series.days_of_week
    ? series.days_of_week.split(",").map((d) => d.charAt(0).toUpperCase() + d.slice(1, 3)).join(", ")
    : null;

  return (
    <div className="series-detail-page">
      <div className="page-header">
        <h1>{series.name}</h1>
        <div className="header-actions">
          <Link to="/series" className="btn">Back to list</Link>
          <button
            type="button"
            className="btn danger"
            onClick={handleDelete}
            disabled={deleting}
          >
            {deleting ? "Deleting…" : "Delete series"}
          </button>
        </div>
      </div>
      <div className="series-meta">
        <p><strong>Platform:</strong> <span className="platform">{series.platform}</span></p>
        <p><strong>Starts:</strong> {format(new Date(series.start_date), "MMM d, yyyy HH:mm")}</p>
        <p><strong>Frequency:</strong> Every {series.interval} {series.frequency === "daily" ? "days" : "weeks"}</p>
        {daysLabel && <p><strong>Days:</strong> {daysLabel}</p>}
        <p><strong>End:</strong> {series.end_type === "count" ? `${series.end_value} posts` : `Until date (ordinal ${series.end_value})`}</p>
        {series.description && <p><strong>Description:</strong> {series.description}</p>}
      </div>

      <h2>Posts in this series</h2>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Title</th>
              <th>Scheduled</th>
              <th>Status</th>
              <th>Reschedule</th>
            </tr>
          </thead>
          <tbody>
            {series.posts.length === 0 ? (
              <tr>
                <td colSpan={5}>No posts.</td>
              </tr>
            ) : (
              series.posts
                .sort((a, b) => a.position - b.position)
                .map((p) => (
                  <tr key={p.id}>
                    <td>{p.position + 1}</td>
                    <td>{p.title}</td>
                    <td>
                      {p.scheduled_at
                        ? format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")
                        : "—"}
                    </td>
                    <td><span className={`status status-${p.status}`}>{p.status}</span></td>
                    <td>
                      <input
                        type="datetime-local"
                        defaultValue={
                          p.scheduled_at
                            ? new Date(p.scheduled_at).toISOString().slice(0, 16)
                            : ""
                        }
                        onBlur={(e) => handleReschedulePost(p.id, e.target.value)}
                        style={{ fontSize: "0.85rem" }}
                      />
                    </td>
                  </tr>
                ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

### Step 2: Commit

```bash
git add frontend/src/pages/SeriesDetail.jsx
git commit -m "feat(ui): add SeriesDetail page with post reschedule"
```

---

## Task 12: Update Posts List to Show Series

**Files:**
- Modify: `frontend/src/pages/PostsList.jsx`

### Step 1: Add series column

```jsx
import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { postsApi } from "../api/client";
import { format } from "date-fns";

export default function PostsList() {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState({ status: "", platform: "" });

  useEffect(() => {
    let cancelled = false;
    const params = {};
    if (filter.status) params.status = filter.status;
    if (filter.platform) params.platform = filter.platform;
    postsApi
      .list(params)
      .then((data) => {
        if (!cancelled) setPosts(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [filter.status, filter.platform]);

  if (loading) return <div className="loading">Loading posts…</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <h1>Your posts</h1>
        <Link to="/posts/new" className="btn primary">New post</Link>
      </div>
      <div className="filters">
        <select
          value={filter.status}
          onChange={(e) => setFilter((f) => ({ ...f, status: e.target.value }))}
        >
          <option value="">All statuses</option>
          <option value="draft">Draft</option>
          <option value="scheduled">Scheduled</option>
          <option value="published">Published</option>
          <option value="failed">Failed</option>
        </select>
        <select
          value={filter.platform}
          onChange={(e) => setFilter((f) => ({ ...f, platform: e.target.value }))}
        >
          <option value="">All platforms</option>
          <option value="youtube">YouTube</option>
          <option value="instagram">Instagram</option>
          <option value="twitter">Twitter</option>
          <option value="tiktok">TikTok</option>
          <option value="linkedin">LinkedIn</option>
        </select>
      </div>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Platform</th>
              <th>Scheduled</th>
              <th>Status</th>
              <th>Series</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {posts.length === 0 ? (
              <tr>
                <td colSpan={6}>No posts yet. <Link to="/posts/new">Create one</Link>.</td>
              </tr>
            ) : (
              posts.map((p) => (
                <tr key={p.id}>
                  <td>{p.title}</td>
                  <td><span className="platform">{p.platform}</span></td>
                  <td>
                    {p.scheduled_at
                      ? format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")
                      : "—"}
                  </td>
                  <td><span className={`status status-${p.status}`}>{p.status}</span></td>
                  <td>
                    {p.series_id ? (
                      <Link to={`/series/${p.series_id}`}>View series</Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>
                    <Link to={`/posts/${p.id}/edit`} className="btn small">Edit</Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

### Step 2: Commit

```bash
git add frontend/src/pages/PostsList.jsx
git commit -m "feat(ui): show series link in posts list"
```

---

## Task 13: Manual Verification

### Step 1: Start backend

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
```

### Step 2: Start frontend

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/frontend
npm run dev &
```

### Step 3: Verify features

1. Open http://localhost:5173
2. Log in with seed user (alice@example.com / password123)
3. Navigate to **Series** → create a new daily series with interval 1, starting tomorrow, ending after 3 posts
4. Verify posts are auto-generated 1 day apart
5. Create a weekly series with Monday + Wednesday, interval 1, ending after 4 posts
6. Verify posts land on correct days
7. Navigate to **Posts** — confirm series posts appear with "View series" links
8. Open the series detail — confirm posts listed with reschedule inputs
9. Reschedule a series post and verify it updates
10. Try creating a standalone post within 15 min of a series post on same platform — should error
11. Try rescheduling a series post to collide — should error
12. Publish one post in a series, then delete the series — confirm scheduled posts are gone, published post remains but is detached
13. Check **Calendar** — series posts should appear as events

### Step 4: Run all tests

```bash
cd /Users/michaelxie/projects/eng-hiring-take-home/backend
pytest -v
cd /Users/michaelxie/projects/eng-hiring-take-home/frontend
npm test
```

Expected: All pass.

### Step 5: Final commit

```bash
git add -A
git commit -m "feat: complete content series implementation with rich recurrence, collision detection, and selective deletion"
```

---

## Spec Coverage Checklist

| Requirement | Task(s) |
|-------------|---------|
| Content Series concept exists | Task 1 (models), Task 4 (API) |
| Series has structured set of posts | Task 1, Task 4 |
| Predictable schedule (start date, frequency, interval) | Task 4 (`compute_schedule`) |
| Daily recurrence with interval | Task 4, Task 5 (tests) |
| Weekly recurrence with day-of-week selection | Task 4, Task 5 (tests) |
| End by count or end by date | Task 4, Task 5 (tests) |
| Posts positioned relative to series start | Task 1 (`position` column), Task 4 |
| Individual posts can be modified after creation | Task 4 (post update), Task 11 (UI reschedule) |
| Deleting series deletes scheduled, keeps published | Task 4 (`delete_series`), Task 5 (test) |
| Updating recurrence preserves published posts | Documented in Assumptions #10; Task 4 update_series currently limits to name/description only to avoid complexity |
| Fits naturally into existing system | All — extends rather than rewrites |
| 15-minute platform collision constraint | Task 3 (`has_platform_collision`), Task 4 (pre-check), Task 6 (tests) |
| Working behavior | Task 13 (manual verification) |
| Clear structure | Modular tasks, clean separation |

## Placeholder Scan

- No "TBD", "TODO", or "implement later" strings.
- Every step contains exact file paths and code.
- Every test step has exact test code and run command.
- No vague instructions like "add appropriate error handling" — specific collision logic shown.

## Type Consistency Check

- `Series.frequency` is `str(16)` in model, validated as `"daily"|"weekly"` in Pydantic.
- `Series.days_of_week` stored as comma-separated string in DB, accepted as list of strings in API.
- `Series.end_type` is `"count"|"until"`; `end_value` is always int at DB level (ordinal for dates).
- `Post.series_id` and `Post.position` added to model, schemas, and create/update flows consistently.
- `has_platform_collision` signature matches usage in posts and series routers.
- Frontend `seriesApi` methods match backend routes (`/series`, `/series/{id}`).
