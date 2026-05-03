"""ensure_project_writable Depends 적용 회귀 가드.

design doc §"Archive Write Inventory (T3)" 와 §"자동 생성 흐름 (A2)" 의 모든
write 진입점이 invalid slug → 400, archived → 409, purging → 410 를 반환하는
지 hard assert. 누락 시 worker / candidate path 가 archived project 에 쓰는
buggy 회귀가 다시 등장한다.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server
from models import Database


@pytest.fixture()
def isolated(tmp_path: Path, monkeypatch):  # noqa: ANN001
    db = Database(tmp_path / "validation.db")
    asyncio.run(db.init())

    class _DummyBroker:
        def __init__(self) -> None:
            self.events: list[dict] = []

        async def publish(self, event):  # noqa: ANN001
            self.events.append(event)

    monkeypatch.setattr(server, "db", db)
    monkeypatch.setattr(server, "event_broker", _DummyBroker())
    monkeypatch.setattr(server, "api_key", None)
    return db


def test_batches_rejects_invalid_slug_with_suggestion(isolated) -> None:
    with TestClient(server.app) as client:
        r = client.post(
            "/api/batches",
            json={
                "asset_key": "k",
                "project": "MyGame",
                "category": "character",
                "workflow_category": "sprite",
                "workflow_variants": ["x"],
                "prompts": ["hi"],
            },
        )
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert detail["error"] == "invalid_project_slug"
    assert detail["suggestion"] == "mygame"


def test_workflows_generate_rejects_invalid_slug(isolated) -> None:
    with TestClient(server.app) as client:
        r = client.post(
            "/api/workflows/generate",
            json={
                "project": "1invalid",
                "asset_key": "k",
                "workflow_category": "sprite",
                "workflow_variant": "x",
                "prompt": "x",
            },
        )
    assert r.status_code == 400
    assert r.json()["detail"]["error"] == "invalid_project_slug"


def test_scan_rejects_invalid_slug(isolated, tmp_path: Path) -> None:
    with TestClient(server.app) as client:
        r = client.post(
            "/api/projects/scan",
            json={
                "project": "MyGame",
                "root_path": str(tmp_path),
            },
        )
    assert r.status_code == 400
    assert r.json()["detail"]["error"] == "invalid_project_slug"


def test_batches_archived_project_returns_409(isolated) -> None:
    db: Database = isolated
    asyncio.run(db.upsert_project_idempotent("locked-down"))
    asyncio.run(db.archive_project("locked-down"))
    with TestClient(server.app) as client:
        r = client.post(
            "/api/batches",
            json={
                "asset_key": "k",
                "project": "locked-down",
                "category": "character",
                "workflow_category": "sprite",
                "workflow_variants": ["x"],
                "prompts": ["hi"],
            },
        )
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["error"] == "project_archived"


def test_batches_purging_project_returns_410(isolated) -> None:
    db: Database = isolated
    asyncio.run(db.upsert_project_idempotent("being-purged"))
    asyncio.run(db.set_project_purge_status("being-purged", "purging"))
    with TestClient(server.app) as client:
        r = client.post(
            "/api/batches",
            json={
                "asset_key": "k",
                "project": "being-purged",
                "category": "character",
                "workflow_category": "sprite",
                "workflow_variants": ["x"],
                "prompts": ["hi"],
            },
        )
    assert r.status_code == 410
    assert r.json()["detail"]["error"] == "project_being_purged"


def test_unknown_valid_slug_auto_creates_registry_row(isolated) -> None:
    """미등록 + valid slug → 자동 등록 (이후 enqueue/expand 결과는 별도)."""
    db: Database = isolated
    assert asyncio.run(db.get_project("never-seen-slug")) is None
    with TestClient(server.app) as client:
        # workflow_variants 가 비어있어 expand 결과 비어 400 이 떨어지지만
        # ensure_project_writable 가 먼저 INSERT 하므로 그 효과는 남음.
        client.post(
            "/api/batches",
            json={
                "asset_key": "k",
                "project": "never-seen-slug",
                "category": "character",
                "workflow_category": "sprite",
                "workflow_variants": [],
                "prompts": [],
            },
        )
    after = asyncio.run(db.get_project("never-seen-slug"))
    assert after is not None
    assert after["slug"] == "never-seen-slug"


def test_archived_blocks_revalidate(isolated) -> None:
    """S8 회귀 가드: /api/projects/{p}/revalidate 도 archived 면 409."""
    db: Database = isolated
    asyncio.run(db.upsert_project_idempotent("locked-reval"))
    asyncio.run(db.archive_project("locked-reval"))
    with TestClient(server.app) as client:
        r = client.post("/api/projects/locked-reval/revalidate")
    assert r.status_code == 409
    assert r.json()["detail"]["error"] == "project_archived"


def test_archived_blocks_retry_failed(isolated) -> None:
    """S8: /api/batches/{id}/retry-failed 가 archived 일 때 409."""
    db: Database = isolated

    async def seed_batch_with_failed_task() -> None:
        import aiosqlite

        await db.upsert_project_idempotent("retry-blocked")
        await db.create_job("job-r", "generation", None)
        await db.enqueue_generation_task(
            {
                "job_id": "job-r",
                "project": "retry-blocked",
                "asset_key": "k",
                "category": "sprite",
                "prompt": "x",
                "negative_prompt": None,
                "model_name": "m",
                "width": 64,
                "height": 64,
                "steps": 1,
                "cfg": 1.0,
                "sampler": "DPM++ 2M",
                "expected_size": 64,
                "max_colors": 32,
                "max_retries": 3,
                "batch_id": "bx",
                "seed": 1,
            }
        )
        async with aiosqlite.connect(db.db_path) as conn:
            await conn.execute(
                "UPDATE generation_tasks SET status='failed' WHERE batch_id=?",
                ("bx",),
            )
            await conn.commit()
        await db.archive_project("retry-blocked")

    asyncio.run(seed_batch_with_failed_task())
    with TestClient(server.app) as client:
        r = client.post("/api/batches/bx/retry-failed")
    assert r.status_code == 409
    assert r.json()["detail"]["error"] == "project_archived"


def test_archived_blocks_candidate_reject(isolated) -> None:
    """S8: candidate reject 도 archived 면 409."""
    db: Database = isolated

    async def seed_candidate() -> None:
        await db.upsert_project_idempotent("cherry-locked")
        await db.insert_asset_candidate(
            project="cherry-locked",
            asset_key="k",
            slot_index=0,
            job_id="job-c",
            image_path="/tmp/x.png",
            width=64,
            height=64,
            color_count=10,
            validation_status="pass",
            validation_message=None,
            generation_seed=1,
            generation_model=None,
            generation_prompt="p",
            metadata_json=None,
            batch_id="bc",
        )
        # archive AFTER candidate insert (archive 가드는 worker 에서 다른 path).
        await db.archive_project("cherry-locked")

    asyncio.run(seed_candidate())
    # 가드 검증을 위해 candidate id 를 먼저 조회.
    import aiosqlite

    async def get_cid() -> int:
        async with aiosqlite.connect(db.db_path) as conn:
            cursor = await conn.execute(
                "SELECT id FROM asset_candidates WHERE project=? LIMIT 1",
                ("cherry-locked",),
            )
            row = await cursor.fetchone()
            return int(row[0])

    cid = asyncio.run(get_cid())
    with TestClient(server.app) as client:
        r = client.post(f"/api/batches/bc/candidates/{cid}/reject")
    assert r.status_code == 409
    assert r.json()["detail"]["error"] == "project_archived"


def test_archived_blocks_workflows_generate(isolated) -> None:
    db: Database = isolated
    asyncio.run(db.upsert_project_idempotent("frozen"))
    asyncio.run(db.archive_project("frozen"))
    with TestClient(server.app) as client:
        r = client.post(
            "/api/workflows/generate",
            json={
                "project": "frozen",
                "asset_key": "k",
                "workflow_category": "sprite",
                "workflow_variant": "x",
                "prompt": "y",
            },
        )
    assert r.status_code == 409
