# feat(server): cherry_pick_url 응답 필드 + `/cherry-pick?run=` redirect

## 증상

Asset Design Relay 등 외부 에이전트가 사용자에게 노출하는 cherry-pick
링크가 빈 큐 화면으로 떨어졌다. 실제 케이스:

```
http://localhost:47823/cherry-pick?run=1d133dad-bd46-4e49-ae4d-449dd37af5a4
  → 302 → /app/queue   (← 빈 화면)
```

## 원인

두 개의 mismatch:

1. **응답에 cherry-pick URL 자체가 없었다.**
   `POST /api/workflows/generate` 응답에 `job_id` / `batch_id` 는 있지만
   `cherry_pick_url` 필드는 없음 — 외부 에이전트가 URL 을 *직접 합성*해야
   했고, 합성 규칙이 잘못되면 잘못된 링크를 그대로 노출함. (스킬 문서에는
   `"cherry_pick_url": "/cherry-pick?run=run_xxx"` 예시가 있었으나
   실제 서버에는 그 필드가 없는 허구 — `git grep -n cherry_pick_url`
   결과 `server.py` 0건.)

2. **`/cherry-pick?run=<job_id>` 라우트가 없었다.**
   `server.py:1327 cherry_pick_redirect()` 가 `batch_id` 쿼리만 받음.
   `run` 쿼리는 무시되고 `/app/queue` fallback. 외부 에이전트는 응답
   에서 `job_id` 를 받지만 batch_id 룩업 endpoint 가 없어 `?run=`
   을 합성하던 것.

## 수정

### server.py

- **`cherry_pick_url` 필드를 generate 응답에 추가**
  (server.py:2306). manual 모드는 `/app/cherry-pick/<batch_id>`,
  bypass 모드는 `None` (cherry-pick UI 에 안 뜸). 외부 에이전트의 SSOT.

- **`/cherry-pick?run=<job_id>` 라우트 추가**
  (server.py:1327~). job_id → batch_id 룩업 후 `/app/cherry-pick/<batch_id>`
  로 redirect. `batch_id` 쿼리와 동시 사용 시 `batch_id` 우선
  (DB 룩업 회피). open-redirect 가드는 기존 `^[A-Za-z0-9_-]{1,64}$`
  화이트리스트 그대로 적용.

### models.py

- **`Database.get_batch_id_for_job(job_id)` 추가**
  (models.py:1120). 한 job 의 모든 task 가 같은 batch_id 를 공유하므로
  `LIMIT 1`. batch_id NULL 또는 job 미존재면 None.

### tests

- **`tests/test_redirect.py` +4 케이스**
  - `?run=<job_id>` 정상 룩업 (DB seed → redirect)
  - 미존재 job → `/app/queue` fallback
  - 인젝션 페이로드 (`../`, CRLF, 65자) → 정규식 컷
  - `batch_id` + `run` 동시 → `batch_id` 우선

- **`tests/test_workflow_endpoints.py` 회귀 가드 +2**
  - manual 모드 응답에 `cherry_pick_url` = `/app/cherry-pick/<batch_id>`
  - bypass 모드 응답에 `cherry_pick_url` = `None`

## 검증

```
.venv/bin/python -m ruff check .              → All checks passed!
.venv/bin/python -m pytest --ignore=tests/test_generator_comfyui.py -q
                                              → 509 passed in 6.69s
```

baseline 433+ (AGENTS.md §1) → 509 (+5 회귀 가드, +71 기존).

## scope 밖 / 후속

- 스킬 문서 (`sincerity-skills/asset-factory-api/references/api.md`)
  의 `?run=` 예시는 본 PR 머지 후 별도 PR 로 정정 — 더 이상 허구가
  아니라 실 endpoint 가 됨.
- Asset Design Relay 에이전트의 prompt 에 박힌 URL 합성 로직이 있다면
  `cherry_pick_url` 응답 필드를 그대로 echo 하도록 수정 (paperclip 측).
