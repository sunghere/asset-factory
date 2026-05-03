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
   의뢰가 들어와도 `sprite/*` 메인 7종은 모두 1×3 강제. 단발 의뢰가 1×3 으로
   부풀어서 cherry-pick 부담만 늘어남.

**선행 보강** (별 repo): [`sincerity-skills#17`](https://github.com/sunghere/sincerity-skills/pull/17) —
스킬 가이드 보강 ("단일 오브젝트 sprite/* 절대 금지" Pitfall + 4축 셀프체크
+ candidates 8 권장). *행동 가이드* 로 막을 수 있는 부분은 처리됐고, 본 PR
은 *카탈로그 빈 칸 자체* 를 메우는 후속.

## 수정 — Phase 별 (이 PR 은 P0/P1 까지)

### P0 — `sprite/pixel_item` 신규 변형 (캐릭터 아닌 단일 오브젝트 + 알파)

- ComfyUI 워크플로우 JSON: `sprite/Sprite_PixelItem_V1_api.json`
  - V36 Pro stage1 의 *ControlNet 미사용 + 단일 layout* 구조 베이스
  - V38 의 WAS alpha 노드로 알파 추출
- registry 등록 + `meta` 작성 (intent / use_cases / not_for / output_layout
  `single` `alpha:true` / prompt_template — 캐릭터 차단 negative 포함)
- 회귀 테스트 + 실 ComfyUI 호출 검증 (berry bush 한 번)

### P1 — `sprite/single_pose` 신규 변형 (캐릭터 1장 + 알파)

- ComfyUI 워크플로우 JSON: `sprite/Sprite_SinglePose_V1_api.json`
  - sprite/pixel_alpha 베이스, pose_image 를 단일 stick figure 로 swap
  - `pose_grid_1x1_*.png` 신규 에셋 4종 (front/right/back/custom)
- registry 등록 + `meta` (output_layout `single`, alternatives 4종)
- 1×3 강제로 못 풀던 단일 캐릭터 의뢰 해방

### P0/P1 공통 chore

1. 기존 `sprite/*` 6종 (`hires`/`rembg_alpha`/`stage1`/`full`/`v37_pixel`/
   `v37_full`) `meta.not_for` 보강 — 새 변형 안내
2. `recommendations.py` score 룰 보강 — single/crop/item/소품 키워드 페널티,
   warnings ≥ 1 페널티
3. CLI default candidates 4 → 8 (sincerity-skills#17 SKILL 권장과 정합)

## 검증 (P0/P1 완료 후)

```
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest --ignore=tests/test_generator_comfyui.py -q
  → 433+ passed (baseline)

# 실 ComfyUI 호출 (smoke)
af workflow gen sprite/pixel_item ff_v0_spike crop_berry \
  --subject "small berry bush, red and blue berries, green leaves" \
  --candidates 8 --bypass-approval --wait
af workflow gen sprite/single_pose ff_v0_spike test_char \
  --subject "1girl, silver hair twin tails, navy school uniform" \
  --candidates 8 --bypass-approval --wait
```

## scope 밖 / 후속

### P2 (별도 spike PR — `spike/ip-adapter-character-combo`)

**`sprite/character_combo`** — IP-Adapter chain 으로 N장 `single_pose` 호출
+ 캐릭터 일관성 보강. 1×3 의 *상위 호환* (4방향/8방향 자유 조합 + 셀 1개
실패 시 재생성).

P2 는 IP-Adapter ckpt 추가 + 효과 측정이 필요해 작업 분량이 크고, P0/P1
머지 후 별도 spike 로 분리:

1. ComfyUI 에 IP-Adapter Plus + 의존 ckpt 설치
2. `sprite/single_pose` + IP-Adapter chain 로 같은 캐릭터 4방향 생성
3. 일관성 정량 평가 (의상/색조/비율 hash 거리 vs 1×3 baseline)
4. 통과 시 `sprite/character_combo` 변형 + chain 호출 예제 + SKILL 문서화

자세한 작업 항목은 `NEXT.md` 의 "sprite/* 카테고리 빈 칸 — 단일 layout
변형 시리즈" 섹션 참조.

---

## ⚠️ Draft 상태 + 핸드오프

본 PR 은 **추적용 draft**. P0/P1 의 ComfyUI 워크플로우 JSON 작업은 *원격
ComfyUI 서버 (192.168.50.225:8188)* 접근이 필요하므로 **별도 워크플로우
작업자에게 핸드오프** 됩니다.

📄 **핸드오프 문서**: [`docs/handoff/sprite-single-variants.md`](./docs/handoff/sprite-single-variants.md)

워크플로우 작업자가 처리할 산출물:
- `Sprite_PixelItem_V1_api.json` (P0 — 약 10 nodes, V36 Pro stage1 베이스 + 알파 노드)
- `Sprite_SinglePose_V1_api.json` (P1 — 17 nodes, V38 pixel_alpha 베이스 + 단일 pose)
- `pose_grid_1x1_{front,right,back,custom}.png` 4종 (P1 — 단일 stick figure)
- 각각의 검증 호출 결과 PNG 1장씩

JSON 도착 후 멍멍 (코드측) 이 registry/meta/tests/공통 chore 처리하고
ready for review 로 전환합니다.
