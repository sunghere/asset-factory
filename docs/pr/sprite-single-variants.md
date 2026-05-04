## 증상 (관측 사실)

DocGGumi `GGU-663 [FF v0 Spike] 픽셀 스프라이트 재생성: crop_berry (64×64)`
의뢰는 *64×64 단일 픽셀 berry bush (캐릭터 아닌 식물 오브젝트) + 알파 보존*
인데, Asset Design Relay 가 `sprite/pixel_alpha` 변형을 호출 → **1280×640
의 1×3 캐릭터 포즈 시트 4장** 이 생성됨. 형제 5장 시리즈 (crop_wheat,
coin_gold 등 *비-캐릭터 오브젝트*) 도 같은 변형으로 라우팅될 위험.

## 원인 (3겹)

1. **카탈로그 빈 칸** — 단일 픽셀 + 알파 + *캐릭터 아닌* 오브젝트 변형이
   현재 카탈로그에 없음. `sprite/*` 메인 라인업 7종 (`pixel_alpha`/`hires`/
   `rembg_alpha`/`stage1`/`full`/`v37_pixel`/`v37_full`) 은 *모두*
   `pose_grid 1x3` + ControlNet 포즈 강제. `icon/flat` 은 flat 톤 (픽셀아트
   X), `pixel_bg/*` 는 배경 (알파 X), `sprite/v36_pro_stage1` 은 단일
   layout 이지만 알파 X.
2. **recommend 의 false confidence** — top hit `sprite/pixel_alpha` (score
   0.65) + `not_for_warnings: ["scene/background"]` 만 붙어서 Asset Relay 가
   합리적으로 채택. recommend 는 *전체 카탈로그 중 최고점* 을 주는 룰
   기반 분류기지, 카탈로그 빈 칸을 모름.
3. **단일 캐릭터 의뢰도 같은 빈 칸** — *1×3 시트가 아닌 단일 캐릭터 1장*
   의뢰가 들어와도 `sprite/*` 메인 7종은 모두 1×3 강제.

**선행 보강** (별 repo): [`sincerity-skills#17`](https://github.com/sunghere/sincerity-skills/pull/17) (머지) —
스킬 가이드 보강 ("단일 오브젝트 sprite/* 절대 금지" Pitfall + 4축 셀프체크
+ candidates 8 권장). 본 PR 은 *카탈로그 빈 칸 자체* 를 메우는 후속.

## 수정 — Phase 별 (이 PR 은 P0/P1 까지)

### P0 — `sprite/pixel_item` 신규 변형
캐릭터 아닌 단일 픽셀 오브젝트 (작물·아이템·소품·식물·음식·무기 단품) +
알파. GGU-663 형제 5장의 정확한 타겟.

### P1 — `sprite/single_pose` 신규 변형
캐릭터 1장 + 알파. ControlNet 단일 stick figure (front/right/back/custom).
1×3 강제로 못 풀던 단일 캐릭터 의뢰 해방.

### P0/P1 공통 chore
1. 기존 `sprite/*` 6종 `meta.not_for` 보강
2. `recommendations.py` score 룰 보강 (single/crop/item/소품 키워드 페널티)
3. CLI default candidates 4 → 8

## 검증

```
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest --ignore=tests/test_generator_comfyui.py -q
  → 433+ passed (baseline)

af workflow gen sprite/pixel_item tmp_smoke berry_test \
  --subject "small berry bush, red and blue berries, green leaves" \
  --candidates 8 --bypass-approval --wait
af workflow gen sprite/single_pose tmp_smoke char_test \
  --subject "1girl, silver hair twin tails, school uniform" \
  --candidates 8 --bypass-approval --wait
```

---

## 📋 GAP 체크리스트 — 머지까지

본 PR 머지 시점에 모든 항목이 ✅ 되어야 함. 🔴 워크플로우 작업자 / 🟡 코드측
(멍멍) / 🟢 완료.

### Phase A — 기반 작업 ✅ (완료)
- [x] 🟢 NEXT.md 트래킹 섹션 추가 (P0/P1/P2 작업 항목 + 진행 순서)
- [x] 🟢 도메인 문서 `docs/domain/catalog-data-flow.md` (registry.yml +
      *.meta.yaml 데이터 흐름)
- [x] 🟢 핸드오프 문서 v2 `docs/handoff/sprite-single-variants-v2.md`
      (self-contained, meta.yaml 책임 명시)
- [x] 🟢 sincerity-skills#17 머지 (스킬 행동 가이드 보강)

### Phase B — P0 워크플로우 작업자 측 🔴 (대기)
- [ ] 🔴 `workflows/sprite/Sprite_PixelItem_V1_api.json` 작성
      - 베이스: `Sprite_Illustrious_Pro_V36_api_stage1.json` (9 nodes)
      - 변경: V38 의 `Image Remove Background (Alpha)` 노드 추가 = ~10 nodes
      - 해상도: 1024×1024
      - prompt 슬롯 텍스트는 핸드오프 v2 §3 참조
- [ ] 🔴 P0 검증 — berry bush 1장 생성 → PR 코멘트에 결과 PNG 첨부 +
      사용 ckpt/LoRA 파일명

### Phase C — P0 코드측 🟡 (JSON 도착 후)
- [ ] 🟡 `workflows/sprite/pixel_item.meta.yaml` 작성
      - schema_version: 1
      - intent / use_cases / not_for / output_layout (kind: single, alpha: true)
      - tags / prompt_template (base_positive/base_negative/user_slot)
- [ ] 🟡 `workflows/registry.yml` 의 `categories.sprite.variants.pixel_item`
      entry 추가
      - file 경로, outputs 라벨 매핑, validation, defaults (steps/cfg/sampler/
        width/height/negative_prompt preset)
- [ ] 🟡 `tests/test_workflow_endpoints.py` 회귀 가드
      - catalog 응답에 `sprite/pixel_item` 등장 + meta 필드 존재
      - recommend 매칭 케이스 ("pixel item" / "berry bush" 등)
- [ ] 🟡 `tests/test_recommendations.py` 룰 매칭 케이스 추가

### Phase D — P1 워크플로우 작업자 측 🔴 (대기)
- [ ] 🔴 `workflows/sprite/Sprite_SinglePose_V1_api.json` 작성
      - 베이스: `Sprite_..._api_pixel_alpha.json` (17 nodes)
      - 변경: pose_image 가 단일 stick figure PNG, EmptyLatentImage 640×640
- [ ] 🔴 `workflows/sprite/pose_grid_1x1_front.png` (640×640 단일 stick figure)
- [ ] 🔴 `workflows/sprite/pose_grid_1x1_right.png` (640×640)
- [ ] 🔴 `workflows/sprite/pose_grid_1x1_back.png` (640×640)
- [ ] 🔴 `workflows/sprite/pose_grid_1x1_custom.png` (640×640, placeholder)
- [ ] 🔴 P1 검증 — 1girl 1장 생성 → PR 코멘트에 결과 PNG 첨부 + 사용
      ckpt/LoRA

### Phase E — P1 코드측 🟡 (JSON 도착 후)
- [ ] 🟡 `workflows/sprite/single_pose.meta.yaml` 작성
      - input_labels.pose_image.alternatives: [front, right, back, custom]
      - output_layout.kind: single, alpha: true
- [ ] 🟡 `workflows/registry.yml` 의 `categories.sprite.variants.single_pose`
      entry 추가
- [ ] 🟡 `tests/test_workflow_endpoints.py` 회귀 가드 (P0 와 동일 패턴)
- [ ] 🟡 `tests/test_recommendations.py` 룰 매칭 케이스

### Phase F — P0/P1 공통 chore 🟡 (P0/P1 머지 직전)
- [ ] 🟡 기존 `sprite/*` 6종 (`hires` / `rembg_alpha` / `stage1` / `full` /
      `v37_pixel` / `v37_full`) 의 `meta.not_for` 보강
      - `"single object/item/crop without character — use sprite/pixel_item"`
      - `"single character without pose sheet — use sprite/single_pose"`
- [ ] 🟡 `recommendations.py` score 룰 보강
      - query 의 `single`/`1장`/`crop`/`item`/`coin`/`소품`/`아이템` 키워드 →
        `pose_grid` layout 변형에 강한 negative score
      - query 에 `1girl`/`1boy`/`character` 없고 오브젝트 명사 (`berry`/`bush`/
        `flower`/`tree`/`coin`/`gem`/`sword`/`shield`) 가 있으면 `pixel_item`
        가산점
      - `not_for_warnings` 1개 이상이면 score 강제 페널티
- [ ] 🟡 CLI default candidates 4 → 8
      - `cli/commands/workflow.py` + `server.py` 의 `WorkflowGenerateRequest`
      - sincerity-skills#17 의 SKILL Pitfall #17 권장과 정합

### Phase G — 머지 직전 검증 🟡
- [ ] 🟡 `.venv/bin/python -m ruff check .` PASS
- [ ] 🟡 `.venv/bin/python -m pytest --ignore=tests/test_generator_comfyui.py -q`
      → 기존 baseline + 신규 테스트 모두 PASS
- [ ] 🟡 실 ComfyUI 호출 smoke (P0 berry bush + P1 1girl) — JSON 도착 후
      코드측 환경에서 재검증
- [ ] 🟡 PR draft → ready for review 전환
- [ ] 🟡 CI status check 모두 SUCCESS (AGENTS.md §2 폴링 패턴)
- [ ] 🟡 인라인 리뷰 댓글 0건 또는 모두 stale

### Phase H — 머지 후 후속 (별 PR / 별 spike)
- [ ] ⚪ P2 (`sprite/character_combo` — IP-Adapter chain) 별 spike PR 시작
- [ ] ⚪ DocGGumi `GGU-663` 형제 5장 (crop_berry / crop_wheat / coin_gold /
      monster_fox / monster_mole) 재시도 — Asset Design Relay 가 새 변형
      사용

---

## scope 밖 / 후속

### P2 (별 spike PR — `spike/ip-adapter-character-combo`)
**`sprite/character_combo`** — IP-Adapter chain 으로 N장 `single_pose` 호출
+ 캐릭터 일관성 보강. 1×3 의 *상위 호환* (4방향/8방향 자유 조합 + 셀 1개
실패 시 재생성).

P2 는 IP-Adapter ckpt 추가 + 효과 측정이 필요해 작업 분량이 크고, P0/P1
머지 후 별도 spike 로 분리.

자세한 작업 항목은 `NEXT.md` 의 "sprite/* 카테고리 빈 칸 — 단일 layout
변형 시리즈" 섹션 참조.

---

## ⚠️ Draft 상태 + 핸드오프

본 PR 은 **추적용 draft**. P0/P1 의 ComfyUI 워크플로우 JSON 작업은 *원격
ComfyUI 서버 (192.168.50.225:8188)* 접근이 필요하므로 **별도 워크플로우
작업자에게 핸드오프** 됩니다.

📄 **핸드오프 문서 v2**: [`docs/handoff/sprite-single-variants-v2.md`](./docs/handoff/sprite-single-variants-v2.md)
(self-contained — 다른 문서 안 읽어도 작업 가능)

📄 **도메인 문서**: [`docs/domain/catalog-data-flow.md`](./docs/domain/catalog-data-flow.md)
(카탈로그 데이터 흐름 — registry.yml + *.meta.yaml + ComfyUI 의 책임 분리)

JSON 도착 후 멍멍 (코드측) 이 meta.yaml / registry entry / tests / 공통
chore 처리하고 ready for review 로 전환합니다.
