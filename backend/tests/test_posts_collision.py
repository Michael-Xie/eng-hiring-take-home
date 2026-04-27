import pytest
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient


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
