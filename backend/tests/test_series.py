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
            "end_value": until.date().isoformat(),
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
            "end_value": 3,
        },
    )
    series_id = create.json()["id"]
    failed_post_id = create.json()["posts"][0]["id"]
    published_post_id = create.json()["posts"][1]["id"]
    scheduled_post_id = create.json()["posts"][2]["id"]

    # Mark posts as failed and published
    await client.patch(
        f"/api/posts/{failed_post_id}",
        headers=auth_headers,
        json={"status": "failed"},
    )
    await client.patch(
        f"/api/posts/{published_post_id}",
        headers=auth_headers,
        json={"status": "published"},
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
