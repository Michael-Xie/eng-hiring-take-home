# Content Series Support

## Approach

I extended the Creator Scheduler to support **Content Series** — structured sets of posts that follow a predictable schedule. The implementation covers backend models, API endpoints, collision detection, and a full frontend UI.

### Backend

**Model layer** — Added a `Series` model with rich recurrence fields (`frequency`, `interval`, `days_of_week`, `end_type`, `end_value`) and linked `Post` to `Series` via `series_id` (nullable FK) and `position` columns.

**Schema layer** — Created `SeriesBase` / `SeriesCreate` / `SeriesUpdate` / `SeriesResponse` Pydantic schemas. Validators enforce `days_of_week` for weekly frequency and normalize `until` date strings to ordinals for storage.

**API layer** — Built a complete `series.py` router:
- `POST /api/series` — computes the full schedule from recurrence rules, pre-checks collisions for every generated post, creates the series, then bulk-creates posts with auto-generated titles (`"Series Name — Part N"`)
- `GET /api/series` and `GET /api/series/{id}` — list and detail with eager-loaded posts via `selectinload`
- `PATCH /api/series/{id}` — updates series metadata only (name/description)
- `DELETE /api/series/{id}` — deletes unpublished posts (scheduled/draft/failed) and detaches published posts by nulling `series_id` and `position`

**Collision detection** — Extracted `has_platform_collision()` into `utils.py`. It queries for any post on the same platform within ±15 minutes, used in both standalone post create/update and series creation.

**Tests** — Added 12 new backend tests covering daily recurrence, weekly with days-of-week, end-by-date, series retrieval, selective deletion, collision rejection, validation errors, and auth requirements.

### Frontend

**API client** — Added `seriesApi` and `parseApiDateTime()` helper. The backend returns naive datetime strings, so the helper appends `Z` to treat them as UTC before converting to local time for display.

**Pages** — Built three new pages:
- `SeriesList` — table of all series with platform, frequency, and start date
- `SeriesEdit` — creation form with name, description, platform, start date, frequency (daily/weekly), interval, day-of-week toggles (weekly only), and end type (count or until date)
- `SeriesDetail` — view series info, list all generated posts, reschedule individual posts inline, and delete the series with confirmation

**Navigation** — Added "Series" to the top nav and wired all routes in `App.jsx`.

**PostsList** — Added a "Series" column showing the actual series name (fetched in parallel) with a link to the series detail page.

## Assumptions

1. **Recurrence editing is out of scope** — Once a series is created, its recurrence pattern (frequency, interval, days, end rule) cannot be changed. This mirrors real-world calendar apps where changing the recurrence rule of an existing series is complex and often handled by deleting and recreating.
2. **Published posts are sacred** — When a series is deleted, published posts remain as standalone posts. Only scheduled/draft/failed posts are removed. This protects content that has already gone live.
3. **Individual post editing is allowed** — Posts within a series can be rescheduled individually via the series detail page or edited like any other post. This gives creators flexibility for one-off changes without breaking the series abstraction.
4. **15-minute gap applies to all posts on the same platform** — Both standalone posts and series-generated posts participate in collision detection. A series cannot be created if any of its generated posts would collide with an existing post.

## Tradeoffs

1. **SQLite + naive datetimes** — The existing system uses SQLite which stores datetimes as text without timezone info. I worked around this on the frontend by treating returned strings as UTC, but a production system should use timezone-aware datatypes (e.g., PostgreSQL with `TIMESTAMPTZ`).
2. **No database migrations** — New columns (`series_id`, `position`) are added via SQLAlchemy `create_all`. For a production app, Alembic migrations would be required.
3. **Simplified recurrence rules** — I supported daily and weekly with interval and days_of_week, but monthly/yearly recurrence and more complex patterns (e.g., "every second Tuesday") were skipped to stay within the timebox.
4. **No batch reschedule** — Individual posts can be rescheduled, but there's no way to shift the entire series forward/backward. That would require recalculating and re-validating all post times.

## What I Would Improve With More Time

1. **Full recurrence editing** — Allow updating a series' recurrence rule with options to apply changes to future posts only or all posts.
2. **Batch operations** — Shift an entire series by N days, or bulk-update the status of all series posts.
3. **Conflict resolution UI** — Instead of rejecting a series outright on collision, show the user which posts conflict and let them adjust.
4. **Drag-and-drop calendar** — Integrate series posts into the existing calendar view and allow drag-to-reschedule.
5. **Timezone awareness** — Store creator timezone preference and display all times in that timezone rather than the browser's local timezone.
6. **Frontend tests** — Add Vitest tests for the new series components (SeriesList, SeriesEdit, SeriesDetail).

## Loom Video

[Link to video walkthrough]
