"""CodeQL 대응 — /cherry-pick 오래된 북마크 리다이렉트 안전성.

``cherry_pick_redirect`` 는 외부에서 주어지는 ``batch_id`` 를 URL 경로에 꽂기
때문에 과거 CodeQL 에서 open-redirect 로 잡혔다. fix 는 ``^[A-Za-z0-9_-]{1,64}$``
정규식에 맞는 값만 받아 ``/app/cherry-pick/<id>`` 로 보내고, 그 외에는 전부
``/app/queue`` 로 떨어뜨리는 것. 이 테스트는 그 계약을 핀으로 고정한다.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

import server


def _client() -> TestClient:
    # API key / DB 격리는 필요 없다 (redirect 는 read-only, 전역 의존성 없음).
    return TestClient(server.app)


def test_root_redirects_to_app_spa() -> None:
    """루트 `/` 는 신규 SPA 엔트리 `/app/` 로 보낸다."""
    with _client() as client:
        r = client.get("/", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/app/"


def test_redirect_valid_batch_id_goes_to_app_cherry_pick() -> None:
    with _client() as client:
        r = client.get("/cherry-pick?batch_id=btc_ABC-123", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/app/cherry-pick/btc_ABC-123"


def test_redirect_missing_batch_id_goes_to_queue() -> None:
    with _client() as client:
        r = client.get("/cherry-pick", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/app/queue"


def test_redirect_empty_batch_id_goes_to_queue() -> None:
    with _client() as client:
        r = client.get("/cherry-pick?batch_id=", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/app/queue"


def test_redirect_rejects_external_url_injection() -> None:
    """``//evil.example`` · ``https://evil.example`` 같은 외부 URL 시도."""
    payloads = [
        "//evil.example/pwn",
        "https://evil.example",
        "http://evil.example/redir",
        "/app/../../etc/passwd",
        "btc_ok/../../drop",
    ]
    with _client() as client:
        for payload in payloads:
            r = client.get("/cherry-pick", params={"batch_id": payload}, follow_redirects=False)
            assert r.status_code == 302, payload
            assert r.headers["location"] == "/app/queue", payload


def test_redirect_rejects_crlf_injection() -> None:
    """헤더 인젝션 고전 — ``\\r\\n`` 섞인 값은 location 에 흘러가면 안 된다."""
    with _client() as client:
        r = client.get(
            "/cherry-pick",
            params={"batch_id": "btc\r\nSet-Cookie: evil=1"},
            follow_redirects=False,
        )
    assert r.status_code == 302
    assert r.headers["location"] == "/app/queue"


def test_redirect_rejects_too_long_batch_id() -> None:
    with _client() as client:
        r = client.get(
            "/cherry-pick",
            params={"batch_id": "a" * 65},
            follow_redirects=False,
        )
    assert r.status_code == 302
    assert r.headers["location"] == "/app/queue"


def test_redirect_accepts_boundary_length_batch_id() -> None:
    safe = "A" * 64
    with _client() as client:
        r = client.get("/cherry-pick", params={"batch_id": safe}, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == f"/app/cherry-pick/{safe}"


# ---------------------------------------------------------------------------
# `/cherry-pick?run=<job_id>` — generate 응답의 job_id 로 cherry-pick UI 진입.
#
# Asset Design Relay 등 외부 에이전트가 ``cherry_pick_url`` 필드 값을
# 그대로 사용자에게 노출할 수 있도록 server 가 job_id → batch_id 룩업을
# 처리한다. 잘못된 / 미존재 / 포맷 오류 job_id 는 ``/app/queue`` 로 떨어진다.
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402  -- 위 테스트와 분리해서 신규 블록만 의존하게


def _isolated_db(monkeypatch, tmp_path):
    """run=… 룩업이 실 DB 를 건드리므로 격리 인스턴스를 만들어 주입."""
    db = server.db.__class__(tmp_path / "redirect_run.db")
    asyncio.run(db.init())
    monkeypatch.setattr(server, "db", db)
    return db


def test_redirect_run_resolves_job_to_batch(monkeypatch, tmp_path) -> None:
    """generate 가 부여한 job_id → batch_id 로 redirect."""
    db = _isolated_db(monkeypatch, tmp_path)
    job_id = "run-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    batch_id = "btc_run_resolves"

    async def _seed():
        await db.create_job(job_id=job_id, job_type="workflow_design", payload=None)
        await db.enqueue_generation_task({
            "job_id": job_id,
            "batch_id": batch_id,
            "project": "p",
            "asset_key": "k",
            "category": "sprite",
            "prompt": "x",
            "negative_prompt": None,
            "model_name": None,
            "width": 64,
            "height": 64,
            "steps": 1,
            "cfg": 1.0,
            "sampler": "DPM++ 2M",
            "expected_size": 64,
            "max_colors": 32,
            "max_retries": 3,
        })

    asyncio.run(_seed())
    with TestClient(server.app) as client:
        r = client.get("/cherry-pick", params={"run": job_id}, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == f"/app/cherry-pick/{batch_id}"


def test_redirect_run_unknown_job_falls_back_to_queue(monkeypatch, tmp_path) -> None:
    _isolated_db(monkeypatch, tmp_path)
    with TestClient(server.app) as client:
        r = client.get(
            "/cherry-pick",
            params={"run": "00000000-0000-0000-0000-000000000000"},
            follow_redirects=False,
        )
    assert r.status_code == 302
    assert r.headers["location"] == "/app/queue"


def test_redirect_run_rejects_unsafe_job_id(monkeypatch, tmp_path) -> None:
    """경로/쿼리 인젝션 페이로드는 DB 룩업 전에 정규식에서 컷."""
    _isolated_db(monkeypatch, tmp_path)
    payloads = [
        "../../etc/passwd",
        "ok/../bad",
        "a" * 65,
        "with space",
        "with\r\nCRLF",
    ]
    with TestClient(server.app) as client:
        for payload in payloads:
            r = client.get("/cherry-pick", params={"run": payload}, follow_redirects=False)
            assert r.status_code == 302, payload
            assert r.headers["location"] == "/app/queue", payload


def test_redirect_batch_id_takes_precedence_over_run(monkeypatch, tmp_path) -> None:
    """둘 다 오면 batch_id 우선 — DB 룩업 없이 즉시 redirect."""
    _isolated_db(monkeypatch, tmp_path)
    with TestClient(server.app) as client:
        r = client.get(
            "/cherry-pick",
            params={"batch_id": "btc_explicit", "run": "ignored-run-id"},
            follow_redirects=False,
        )
    assert r.status_code == 302
    assert r.headers["location"] == "/app/cherry-pick/btc_explicit"
