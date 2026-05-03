# NEXT — 세션 핸드오프

> Transient 문서. 작성/삭제 규칙은 [`CLAUDE.md`](./CLAUDE.md#세션-핸드오프-nextmd) 참조.

_작성: 2026-05-03 · 세션 종료 시점_

---

## 최근작업

### `feat/comfyui-request-paths` 브랜치 — 요청 경로 ComfyUI 마이그레이션

이전 PR (`feat/comfyui-catalog-system`) 이 **읽기** 경로 (catalog/system/dashboard) 를
ComfyUI 로 옮긴 후, 본 PR 에서 **쓰기** 경로 (배치 enqueue + 단일 generate) 도
ComfyUI workflow 기반으로 재작성. A1111 backend 잔재는 deprecation 헤더 + 410
Gone 으로 정리.

**선행 별도 커밋** (`main` 직접): `7b7c676 feat(worker): timeout-based stuck-task
recovery` — `started_at` 컬럼 + `Database.find_and_requeue_stuck_tasks(timeout)`.
본 PR 과 무관, 워커 멈춤 회복용. 본 브랜치는 그 위에서 분기.

**커밋 stack** (예정):

- **server.py — schema + helper + expand 재작성**
  - `BatchCommonParams`: `steps/cfg/sampler` 를 `int|None` (variant default
    override). `width/height` 제거 (workflow_params 슬롯).
  - `DesignBatchRequest`: `models`/`loras` 제거, `workflow_category` (단일) +
    `workflow_variants[]` + `workflow_params_overrides[dict]` 추가. `subject`/
    `prompt_mode`/`style_extra` 도 직접 노출.
  - `seeds_per_combo` 상한 64 → 256 (variants/overrides 가 줄면서 seeds 가
    주된 다양성 축).
  - 신규 `_make_workflow_task(...)` helper — `expand_design_batch` 와
    `workflows_generate` 가 task dict 모양을 공유.
  - `expand_design_batch` 재작성: `prompts × variants × overrides × seeds` 곱집합.
    backend='comfyui' 명시, workflow_category/variant/params_json 채움.
    variant 사전 검증 (등록·available) 후 곱집합 expand.
  - `_enqueue_design_batch` disk guard 가 `max(variant.outputs) × len(tasks)`
    상향.
  - `_format_lora_suffix` 삭제 (A1111 잔재). `LoraSpec` 클래스도 제거.
  - `_extract_tasks_from_spec` 삭제 (A1111 spec 파서, 사용처 없음).
  - `GenerateRequest`/`BatchGenerateRequest` 는 stub 으로 축소 (410 응답 위해
    bare validation 만 유지).

- **server.py — 410 Gone 전환**
  - `_legacy_generate_gone(successor)` helper: 410 + Deprecation/Sunset(+90d)/
    Link rel=successor-version 헤더 + 모듈 1회 logger.warning.
  - `POST /api/generate` → 410, successor `/api/workflows/generate`.
  - `POST /api/generate/batch` → 410, successor `/api/batches`.

- **models.py — list_recent_batches 워크플로우 메타 노출**
  - SELECT 에 `MIN(workflow_category)`, `MIN(backend)` 추가.
  - distinct `workflow_variant` 별도 쿼리로 모은 후 row 에 `workflow_variants`
    리스트 첨부 (한 batch 안에 여러 variant 섞일 가능성 대비).

- **frontend**
  - `static/app/js/api.jsx`: `workflowsGenerate(spec)` 메서드 추가.
    `createDesignBatch` 주석을 워크플로우 곱집합으로 갱신.
  - `static/app/js/screens/BatchNew.jsx` 재작성 (3-step 마법사 유지):
    workflow_category 드롭다운 + variants 멀티셀렉트 + overrides JSON 텍스트
    리스트. prompts × variants × overrides × seeds 곱집합 예상 카운트 라이브
    표시. prefill `?workflow_category&workflow_variant`.
  - `static/app/js/screens/Manual.jsx` 신규 (`/manual` 라우트):
    workflow_category/variant 단일 선택 + prompt + workflow_params + seeds +
    candidates_total → `POST /api/workflows/generate` 호출 후 job 상태 폴링,
    완료되면 cherry-pick 진입 버튼.
  - `static/app/js/screens/Batches.jsx`: `workflow` 컬럼 신설 (category pill +
    variants 라벨, 2 초과 시 `+N`).
  - `static/app/js/chrome.jsx`: 사이드바에 `/manual` 항목 추가
    (assets ↔ batches 사이).
  - `static/app/js/app.jsx`: `/manual` ROUTES 등록.
  - `static/app/manifest.json`: `screens/Manual.jsx` 로드 순서 등록.

- **scripts/dogfood_*.sh** 워크플로우 페이로드로 변환 (A1111 `models/loras`
  매트릭스 → `workflow_category=sprite, workflow_variants=[pixel_alpha],
  workflow_params_overrides=[{}]`). 100장 케이스는 `seeds_per_combo=100` 단일
  combo 로 등가.

- **tests**
  - `tests/test_batch_expand.py` 전면 재작성 (15 cases) — 워크플로우 곱집합
    수학, backend='comfyui' 회귀 가드, override 파라미터 직렬화, missing
    variant → 400, /api/batches 응답에 workflow_variants 노출.
  - `tests/test_auth_policy.py` — write 401/200 체크를 `/api/generate` 에서
    `/api/batches` 로 이전 (기존 410). 신규 `test_legacy_generate*_returns_410`
    2건 (Deprecation/Sunset/Link 헤더 + successor 검증).
  - `tests/test_review_fixes.py` — `test_generate_returns_507_when_disk_low`
    가 `/api/batches` 로 갈아탐 (410 된 endpoint 우회).
  - `tests/test_dogfood_scripts_schema.py` — docstring 만 ComfyUI 기준으로
    갱신 (테스트 자체는 schema validation 그대로).
  - **삭제** `tests/test_generate_batch.py`, `tests/test_spec_parser.py` —
    A1111 spec 파서 / `/api/generate/batch` enqueue 테스트, 모두 dead path.

**검증** (commit 시점):

```
pytest --ignore=tests/test_generator_comfyui.py -q
  → 433 passed
```

**의도적 scope 밖**:
- A1111 백엔드 코드 (`sd_backend.py`, `generator.py`) 의 물리적 제거 —
  CLAUDE.md 약속대로 v0.4.0 메이저에서 처리.
- BatchNew.jsx / Manual.jsx 의 단위 테스트 인프라 — 프로젝트에 jsx 테스트
  러너 자체가 없음. 별도 인프라 PR.

---

## 핸드오프

### 통합 smoke (사용자 외부, ~10min)

```bash
# 백엔드
curl -s localhost:8000/api/health | jq .ok
curl -X POST localhost:8000/api/generate -d '{}' -i | head -1     # 410 Gone
curl -X POST localhost:8000/api/generate/batch -d '{}' -i | head -1  # 410 Gone
curl -I -X POST localhost:8000/api/generate -d '{}'              # Deprecation/Sunset/Link

# 워크플로우 단일 (ComfyUI 떠있어야 함)
curl -X POST localhost:8000/api/workflows/generate \
  -H "Content-Type: application/json" \
  -d '{
    "project":"smoke","asset_key":"test_sprite",
    "workflow_category":"sprite","workflow_variant":"pixel_alpha",
    "subject":"silver hair magical girl in school uniform"
  }' | jq .

# 워크플로우 배치 (3장)
curl -X POST localhost:8000/api/batches \
  -H "Content-Type: application/json" \
  -d '{
    "asset_key":"smoke_batch","project":"smoke",
    "workflow_category":"sprite","workflow_variants":["pixel_alpha"],
    "prompts":["silver hair magical girl in school uniform"],
    "prompt_mode":"legacy","seeds":[1,2,3]
  }' | jq .

curl -s localhost:8000/api/batches?limit=5 | jq '.items[0] | {batch_id, workflow_category, workflow_variants, total}'

# 프론트 (브라우저)
# /app/manual        → workflow_category/variant 셀렉트 + prompt + 1장 생성, job 상태 폴링
# /app/batches/new   → 3-step 마법사. variants 멀티셀렉트, overrides 추가, 곱집합 카운트
# /app/batches       → workflow 컬럼에 category pill + variants 라벨
```

### 환경 이슈 (선행 PR 부터 누적)

- `tests/test_generator_comfyui.py` 는 `aioresponses` 미설치로 collect 에러 —
  본 PR 무관, `.venv/bin/pip install aioresponses==0.7.8` 로 해결.

### 후속

- `sincerity-skills/asset-factory-api/SKILL.md` 갱신 — `/api/workflows/generate`,
  `/api/batches` (DesignBatchRequest 새 schema) 사용 예시 추가, `/api/generate*`
  410 Gone 명시. 별도 PR (skill 은 별도 repo).
- A1111 backend 물리적 제거 (v0.4.0): `sd_backend.py`, `generator.py`,
  `BackendRegistry` 의 a1111 entry, `/api/sd/catalog/*` 엔드포인트, `healthSd`
  api 메서드. 본 PR 머지 후 제거 PR 으로 분리.

---

## sprite/* 카테고리 빈 칸 — 단일 layout 변형 시리즈 (GGU-663 회고)

**브랜치**: `feat/sprite-single-variants` (draft PR — 추적용)
**근거**: DocGGumi `GGU-663 [FF v0 Spike] crop_berry` 사고 회고. 단일 픽셀
*오브젝트* (캐릭터 아닌 작물·아이템·소품) + 알파 의뢰가 들어왔는데
`sprite/*` 메인 라인업 7종 (`pixel_alpha`/`hires`/`rembg_alpha`/`stage1`/
`full`/`v37_pixel`/`v37_full`) 이 *모두* `pose_grid 1x3` + ControlNet 강제라
모두 *세 자세 캐릭터 시트* 가 생성됨. recommend top hit `sprite/pixel_alpha`
(score 0.65) + `not_for_warnings: ["scene/background"]` 만 붙어서 Asset
Relay 가 합리적으로 채택했지만, *카탈로그 자체에 갈 곳이 없는 게 진짜 결함*.

**선행 PR**: `sincerity-skills#17` (스킬 가이드 보강 — "단일 오브젝트
sprite/* 절대 금지" Pitfall 추가). 본 작업은 *카탈로그 빈 칸 자체* 를
메우는 후속.

### P0 — `sprite/pixel_item` 신규 변형

캐릭터 아닌 단일 픽셀 오브젝트 (작물·아이템·소품·식물·음식·무기 단품) +
알파. GGU-663 형제 5장 (crop_berry/crop_wheat/coin_gold 등) 의 정확한
타겟. 작업:

- ComfyUI 워크플로우 JSON 신규: `sprite/Sprite_PixelItem_V1_api.json`
  - V36 Pro stage1 의 *ControlNet 미사용 + 단일 layout* 구조 베이스
  - 알파 추출 단계 추가 (V38 의 WAS alpha 노드)
  - 1024×1024 또는 768×768 (64×64 다운샘플 시 raw 데이터 풍부)
- registry 등록 + `available: true`
- `meta` 작성:
  - `intent`: "Single pixel-art object/item asset (crop, item, prop) with
    transparent BG, no character, no pose grid."
  - `output_layout.kind: single`, `alpha: true`
  - `use_cases`: 작물·아이템·코인·식물·음식·소품 등 비-캐릭터 단품
  - `not_for`: "캐릭터 → sprite/pixel_alpha; 배경 → pixel_bg/*; 다중 포즈/시트
    → sprite/pixel_alpha 또는 full"
  - `prompt_template.base_positive`: "pixel art, single object, transparent
    background, centered, sharp pixel edges, limited palette, no scenery,
    no character, masterpiece, best quality"
  - `prompt_template.base_negative`: 캐릭터 차단 — `1girl, 1boy, person,
    character, multiple poses, 1x3 grid, character sheet, multiple objects`
  - `tags`: `pixel-art transparent-bg single-item no-character no-character`
- 회귀 테스트: `tests/test_workflow_endpoints.py` 에 catalog 노출 + recommend
  매칭 케이스
- 실 ComfyUI 호출로 berry bush 한 번 검증 (af workflow gen sprite/pixel_item
  ff_v0_spike crop_berry --subject "small berry bush, red and blue berries,
  green leaves" --bypass-approval --wait)

### P1 — `sprite/single_pose` 신규 변형

캐릭터 1장 + 알파, ControlNet 단일 stick figure (front/right/back/custom
swap 가능). 1×3 강제로 못 풀던 단일 캐릭터 의뢰 해방. 작업:

- ComfyUI 워크플로우 JSON 신규: `sprite/Sprite_SinglePose_V1_api.json`
  - sprite/pixel_alpha 구조 베이스 — pose_image 만 단일 stick figure 로 swap
  - `pose_grid_1x1_*.png` 신규 에셋 4종 (front/right/back/custom)
  - 알파 추출 동일
- registry 등록
- `meta` 작성 — `output_layout.kind: single`, `alpha: true`,
  `input_labels.pose_image.alternatives: [front, right, back, custom]`
- `prompt_template`: pixel_alpha 의 base_positive 에서 "1x3 pose grid layout"
  / "same character three poses" 제거, 단일 캐릭터 키워드만
- 회귀 테스트 + 실 호출 검증

### P0/P1 공통 — 기존 `sprite/*` 6종 not_for 보강

`sprite/pixel_alpha` 외 (`hires`/`rembg_alpha`/`stage1`/`full`/`v37_pixel`/
`v37_full`) 의 `meta.not_for` 에 추가:
- `"single object/item/crop without character — use sprite/pixel_item"`
- `"single character without pose sheet — use sprite/single_pose"`

### P0/P1 공통 — recommend score 룰 보강

`recommendations.py`:
- query 에 `single` / `1장` / `crop` / `item` / `coin` / `소품` / `아이템`
  키워드 → `pose_grid` layout 변형에 강한 negative score
- query 에 `1girl` / `1boy` / `character` 없고 오브젝트 명사 (`berry`/
  `bush`/`flower`/`tree`/`coin`/`gem`/`sword`/`shield`) 가 있으면
  `pixel_item` 가산점
- `not_for_warnings` 1개 이상이면 score 강제 페널티 (현재는 경고만)

### P0/P1 공통 — CLI default candidates 4 → 8

`cli/commands/workflow.py` + `server.py` 의 default candidates 를 4 → 8.
sincerity-skills#17 의 SKILL 권장 (Pitfall #17) 과 정합. 단발 디자인 탐색은
`--candidates 4` 명시로 가능.

### P2 (보류 — 별도 spike)

**`sprite/character_combo`** — IP-Adapter chain 으로 N장 single_pose 호출 +
캐릭터 일관성 보강. 1×3 의 *상위 호환* 으로 4방향/8방향 시트 자유 조합 + 셀
1개 실패 시 재생성 가능.

P2 는 IP-Adapter ckpt 추가 + 효과 측정이 필요해 작업 분량이 큼. *별도
spike PR* 로 진행:

1. ComfyUI 에 IP-Adapter Plus + 의존 ckpt 설치
2. `sprite/single_pose` + IP-Adapter chain 로 같은 캐릭터 4방향 생성
3. 일관성 정량 평가 (의상/색조/비율 hash 거리 vs 1×3 baseline)
4. 통과 시 `sprite/character_combo` 변형 + chain 호출 예제 + SKILL 문서화

P2 는 P0/P1 머지 후 별도 브랜치 (`spike/ip-adapter-character-combo`) 에서
시작. 본 NEXT 항목 그대로 옮김.

### 진행 순서

1. P0 (`sprite/pixel_item`) — 작업 분량 작음, GGU-663 즉시 해결
2. P1 (`sprite/single_pose`) — 단일 캐릭터 의뢰 해방
3. P0/P1 공통 (not_for 보강 + recommend 룰 + candidates default) — P0/P1
   머지 직전 또는 후속 chore PR
4. P2 — 별도 spike

---
