# 핸드오프 — sprite/* 단일 layout 변형 시리즈 (P0/P1)

> **대상**: ComfyUI 워크플로우 작업자 (원격지 — Mac mini `yoons-macmini` /
> ComfyUI `192.168.50.225:8188` 접근 가능한 분)
> **요청자**: 멍멍 (Sunghere)
> **회고 트리거**: DocGGumi `GGU-663 [FF v0 Spike] crop_berry (64×64)` 사고
> **선행 PR**: [`sincerity-skills#17`](https://github.com/sunghere/sincerity-skills/pull/17) (스킬 가이드 — 머지 대기)
> **본 작업 트래킹 PR**: [`asset-factory#57`](https://github.com/sunghere/asset-factory/pull/57) (draft)
> **연락처**: 본 PR 코멘트 또는 멍멍 직접

---

## 0. 한 줄 요약

`sprite/*` 카테고리에 **단일 layout** 변형 2종 (`pixel_item`, `single_pose`)
을 추가해 주세요. ComfyUI 워크플로우 JSON 2개 + 신규 pose grid PNG 4개가
산출물입니다. 코드 측 (registry/meta/tests) 은 본인이 처리합니다.

---

## 1. 왜 이 작업이 필요한가 (사고 회고)

### 증상

DocGGumi 의뢰 `GGU-663` 은 *64×64 단일 픽셀 berry bush (캐릭터 아닌 식물
오브젝트) + 알파 보존* 인데, Asset Design Relay 가 `sprite/pixel_alpha`
변형을 호출 → **1280×640 의 1×3 캐릭터 포즈 시트 4장** 이 생성됨.
의뢰서에 `1girl/1boy/character` 키워드가 *없는데도* 캐릭터 시트가 강제로
생성된 것이 문제.

### 원인

`sprite/*` 메인 라인업 7종 (`pixel_alpha`/`hires`/`rembg_alpha`/`stage1`/
`full`/`v37_pixel`/`v37_full`) 은 *모두* `pose_grid_1x3_*.png` 를
ControlNet 으로 강제. 따라서:

- *단일* 픽셀 오브젝트 (작물·아이템·소품) + 알파 → 갈 곳이 없음
- *단일* 캐릭터 1장 (1×3 시트 불필요) + 알파 → 갈 곳이 없음

### 형제 의뢰

GGU-663 외에도 `crop_wheat`, `coin_gold`, `monster_mole` 등 *비-캐릭터
오브젝트* 5장 시리즈가 동일 패턴으로 라우팅됨. 본 변형 추가 후 재시도 예정.

---

## 2. ComfyUI 측 작업 (산출물 1·2)

### 산출물 1 — `Sprite_PixelItem_V1_api.json` (P0)

**의도**: 캐릭터 아닌 단일 픽셀 오브젝트 + 알파. 작물·아이템·소품·식물·
음식·무기 단품 전용.

**베이스 추천**: `workflows/sprite/Sprite_Illustrious_Pro_V36_api_stage1.json`
(9 nodes, ControlNet 없음, 단일 layout). 여기에 V38 의 알파 추출 노드
하나만 추가 = 약 10 nodes.

**구조 (예상)**:
```
CheckpointLoaderSimple → LoraLoader ×2
   → CLIPTextEncode ×2 (positive / negative)
   → EmptyLatentImage (1024×1024 또는 768×768)
   → KSampler → VAEDecode
   → Image Remove Background (Alpha)   ← V38 에서 가져오는 노드
   → SaveImage
```

**파라미터 권장**:
- 해상도: **1024×1024** (64×64 다운샘플 시 raw 데이터 풍부)
- steps: 30, cfg: 6.5, sampler: dpmpp_2m, scheduler: karras (V36 과 동일)
- ckpt: V36 Pro stage1 과 동일한 픽셀아트 SDXL 체크포인트 (`pixelArtDiffusionXL_spriteShaper` 또는 동등 — *사용자 확인*)
- LoRA: 픽셀아트 LoRA 슬롯 2개 (V36 Pro stage1 의 것 재사용)
- positive prompt 슬롯: 후술 §4 참조
- **negative prompt 슬롯에 캐릭터 차단 키워드 필수**: `1girl, 1boy, person,
  character, multiple poses, 1x3 grid, character sheet, multiple objects`

**검증 — 한 번 돌려서 확인할 케이스**:
```
positive: small berry bush, red and blue berries, lush green leaves,
          fantasy farm pixel art, transparent background, centered,
          sharp pixel edges, limited palette, no character
negative: (위 캐릭터 차단 키워드)
seed: 42
```
기대 결과:
- ✅ berry bush 1개가 중앙에 그려짐
- ✅ 배경 알파 (PNG-32)
- ❌ 사람/캐릭터/포즈 시트 *0개*
- ✅ 픽셀 톤 유지 (smooth shading X)

### 산출물 2 — `Sprite_SinglePose_V1_api.json` (P1)

**의도**: 캐릭터 1장 + 알파. 1×3 시트가 필요 없는 단일 캐릭터 의뢰용.

**베이스 추천**:
`workflows/sprite/Sprite_Illustrious_PoseGuided_Alpha_V38_api_pixel_alpha.json`
(17 nodes — 거의 그대로 사용). **차이점은 `LoadImage` 가 가리키는 pose
PNG 가 1×3 grid 가 아닌 단일 stick figure** 라는 것뿐.

**구조 (V38 pixel_alpha 와 동일)**:
```
CheckpointLoaderSimple → LoraLoader ×2
   → CLIPTextEncode ×2
   → LoadImage (단일 stick figure PNG)   ← 여기만 다름
   → ControlNetLoader → ControlNetApply
   → EmptyLatentImage (640×640 또는 1024×640 — 단일 셀 사이즈)
   → KSampler → VAEDecode
   → ImageScale (×2 — pixelize 단계)
   → Image Remove Background (Alpha)
   → SaveImage ×3 (stage1 / pixelized / pixel_alpha)
```

**해상도 변경**:
- V38 pixel_alpha 의 `EmptyLatentImage` 가 1280×640 (1×3 시트 raw) → 본
  변형은 **640×640** 또는 **1024×640** 으로 축소 (단일 셀 사이즈)
- 다른 ImageScale 비율은 그대로 유지

**산출물 2-a — pose grid PNG 신규 4종 (별 산출물)**:

V38 의 `pose_grid_1x3_*.png` 가 1×3 stick figure grid 인 것처럼, 단일 figure
PNG 4종이 필요합니다. ComfyUI 의 `input/` 디렉토리 (또는 asset-factory 가
사용하는 pose 디렉토리) 에 배치:

| 파일명 | 내용 | 용도 |
|---|---|---|
| `pose_grid_1x1_front.png` | 정면 stick figure 1개 (640×640) | front 기본 |
| `pose_grid_1x1_right.png` | 우측 옆모습 stick figure 1개 | right view |
| `pose_grid_1x1_back.png` | 뒷모습 stick figure 1개 | back view |
| `pose_grid_1x1_custom.png` | (placeholder — 사용자 업로드용) | custom |

**작성 방법**: V38 의 `pose_grid_1x3_mini_2.5h_1280x640.png` 의 셀 1개 잘라
내거나, OpenPose 에디터 / 직접 그려서 만들어도 OK. 핵심은 **stick figure 가
프레임 중앙에 위치 + 등신 일관성** (V38 default 가 2.5h mini chibi 라 동일
등신 권장).

**검증 — 한 번 돌려서 확인할 케이스**:
```
positive: 1girl, silver hair twin tails, navy school uniform,
          holding a notebook, fantasy pixel art, transparent background
pose_image: pose_grid_1x1_front.png
seed: 42
```
기대 결과:
- ✅ 캐릭터 *1명* (1×3 시트가 아닌 단일)
- ✅ 정면 자세 (pose_grid_1x1_front 와 일치)
- ✅ 알파 배경
- ✅ V38 pixel_alpha 의 시각적 톤과 동일 (ckpt/LoRA/sampler 동일하므로)

---

## 3. 산출물 전달 방법

### Option A (권장) — 직접 commit
워크플로우 작업자가 본 PR 의 브랜치 `feat/sprite-single-variants` 에 직접
push:
```bash
git clone https://github.com/sunghere/asset-factory.git
cd asset-factory
git checkout feat/sprite-single-variants

# 산출물 배치
cp Sprite_PixelItem_V1_api.json    workflows/sprite/
cp Sprite_SinglePose_V1_api.json   workflows/sprite/
cp pose_grid_1x1_*.png             <pose 디렉토리 — 멍멍 확인 후 결정>

git add -A
git commit -m "feat(workflow): sprite/pixel_item + sprite/single_pose JSON + pose 1x1 grid PNG 4종"
git push
```

### Option B — 파일만 전달
멍멍/본인에게 zip / Drive 링크 / 직접 첨부로 전달. 본인이 PR 에 commit.

### 어느 쪽이든 같이 첨부하면 좋은 것

- 검증 호출 결과 PNG 1장씩 (P0/P1 각 1장) — 본 PR 코멘트에 첨부
- 사용한 ckpt 파일명 + LoRA 파일명 (원격 ComfyUI `192.168.50.225:8188` 의
  `/object_info` 에서 확인 가능)
- 노드 ID 변경 사항 (V36/V38 base 와 다른 부분이 있으면 한 줄)

---

## 4. positive/negative prompt 슬롯의 정확한 base

코드 측 작업에서 `meta.prompt_template.base_positive` / `base_negative` 가
JSON 안의 `CLIPTextEncode` 노드에 *주입* 됩니다. 두 값이 **노드 안의 텍스트
와 일치** 해야 합니다 (registry 의 patcher 가 substring 매칭으로 swap).

### `Sprite_PixelItem_V1_api.json` (P0)

**positive 노드 (예: id "6") 의 text**:
```
pixel art, single object, transparent background, centered,
sharp pixel edges, limited palette, no scenery, no character,
masterpiece, best quality, very aesthetic
```

**negative 노드 (예: id "7") 의 text**:
```
(worst quality, low quality:1.4), blurry, jpeg artifacts, deformed,
watermark, text, signature, photorealistic, 3d, realistic, photo,
smooth shading, anti-aliasing, gradient background, complex background,
1girl, 1boy, person, character, multiple poses, 1x3 grid,
character sheet, multiple objects, scenery
```

### `Sprite_SinglePose_V1_api.json` (P1)

**positive 노드 의 text** (V38 pixel_alpha 에서 1×3 키워드 제거):
```
pixel_character_sprite, sprite, (pixel art:1.5), white background,
single character, single pose, consistent character design,
sharp pixel edges, limited palette, centered character,
no scenery, no background props,
masterpiece, best quality, very aesthetic
```

**negative 노드 의 text** (V38 pixel_alpha 와 동일):
```
(worst quality, low quality:1.4), blurry, jpeg artifacts, deformed, bad anatomy,
watermark, text, signature, photorealistic, 3d, realistic, photo,
smooth shading, anti-aliasing, smooth lines, blurred edges,
gradient background, complex background, scenery,
different sizes, varying scale, oversized character, height variation,
close-up, upper body, portrait, cropped character, headshot,
floating sword, detached weapon, levitating sword, separated weapon,
sword in air, weapon hovering, weapon next to character, disembodied weapon,
1x3 grid, multiple poses, character sheet, three poses
```

> ⚠️ 두 변형 모두 **negative 의 끝부분에 "1x3 grid, multiple poses,
> character sheet" 명시 필수** — 이게 없으면 SDXL 이 학습된 패턴 (sprite =
> 1×3 grid) 으로 회귀합니다.

---

## 5. 인프라 정보

### ComfyUI 서버
- 호스트: `192.168.50.225:8188` (LAN 내 Windows 머신, RTX 4080 SUPER)
- 노드 클래스 카탈로그: `curl http://192.168.50.225:8188/object_info`
- 사용 가능 ckpt/LoRA: `/object_info` 응답의 `CheckpointLoaderSimple` /
  `LoraLoader` 항목 참조

### Asset Factory 서버
- 호스트: Mac mini `yoons-macmini`
- 본체: `127.0.0.1:8000` (loopback only — 본 머신 안에서만 직접 접근)
- LAN 포워더: `yoons-macmini:8001 → 8000` (Tailscale/LAN 접근용)
- 워크플로우 디렉토리: `~/workspace/asset-factory/workflows/sprite/`
- 본체 재시작: `cd ~/workspace/asset-factory && ./run-dev.sh restart`

### 워크플로우 등록 검증 (멍멍 측)
산출물 commit 후 본인이 처리:
```bash
af workflow catalog | grep -A2 pixel_item
af workflow catalog | grep -A2 single_pose

af workflow gen sprite/pixel_item tmp_smoke berry_test \
  --subject "small berry bush, red and blue berries, green leaves" \
  --candidates 1 --bypass-approval --wait

af workflow gen sprite/single_pose tmp_smoke char_test \
  --subject "1girl, silver hair twin tails, school uniform" \
  --candidates 1 --bypass-approval --wait
```

---

## 6. 본 PR 머지까지의 작업 분담

| Phase | 작업 | 담당 | 상태 |
|---|---|---|---|
| 추적 | NEXT.md 트래킹 + draft PR | 멍멍 (코드측) | 🟢 완료 (PR #57) |
| 스킬 | sincerity-skills 가드 | 멍멍 | 🟢 완료 ([PR #17](https://github.com/sunghere/sincerity-skills/pull/17)) |
| **P0 워크플로우 JSON** | `Sprite_PixelItem_V1_api.json` | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P0 검증** | berry bush 한 번 돌려서 결과 PNG 첨부 | **워크플로우 작업자** | 🔴 본 핸드오프 |
| P0 registry/meta | `workflow_registry.py` 등록 + meta 작성 | 멍멍 (코드측) | 🟡 JSON 도착 후 |
| P0 tests | catalog 노출 + recommend 매칭 회귀 가드 | 멍멍 (코드측) | 🟡 JSON 도착 후 |
| **P1 워크플로우 JSON** | `Sprite_SinglePose_V1_api.json` | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P1 pose grid PNG** | `pose_grid_1x1_*.png` 4종 | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P1 검증** | 1girl 한 번 돌려서 결과 PNG 첨부 | **워크플로우 작업자** | 🔴 본 핸드오프 |
| P1 registry/meta | 동상 | 멍멍 (코드측) | 🟡 JSON 도착 후 |
| P0/P1 공통 chore | 기존 6종 not_for + recommend 룰 + candidates 4→8 | 멍멍 (코드측) | 🟡 P0/P1 머지 직전 |

> 🔴 = 워크플로우 작업자 처리, 🟡 = JSON 도착 후 멍멍 처리

---

## 7. 자주 묻는 질문

**Q. V36 Pro stage1 의 ckpt/LoRA 가 픽셀 오브젝트에도 잘 맞나요?**
A. V36 Pro 가 캐릭터 학습 비중이 높지만 negative prompt 의 캐릭터 차단
키워드 + positive 의 `single object, no character` 로 회피 가능합니다.
첫 검증 호출 후 결과 톤이 부족하면 LoRA 를 *비-캐릭터 일반 픽셀아트
LoRA* 로 swap 가능 — 결과 보고 결정.

**Q. pose_grid_1x1_*.png 의 정확한 사이즈는?**
A. V38 의 `pose_grid_1x3_mini_2.5h_1280x640.png` 가 1280×640 (셀당 426×640)
이므로 단일 셀 기준 **640×640** 권장. P1 의 `EmptyLatentImage` 도 동일.

**Q. ComfyUI 가 "Save (API Format)" 으로 export 한 JSON 형식이 맞나요?**
A. 네, 기존 `workflows/sprite/*_api*.json` 모두 API Format. UI Format 의
`workflow.json` 은 별 양식이라 사용 불가 — *반드시 API Format*.

**Q. 검증 호출 PNG 는 어디에 첨부?**
A. 본 PR (#57) 코멘트에 drag-drop 으로 첨부. GitHub 자동 호스팅됨.

---

## 8. 완료 정의 (Done)

다음 모두 만족 시 P0/P1 워크플로우 작업 완료:

- [ ] `workflows/sprite/Sprite_PixelItem_V1_api.json` 본 PR 브랜치에 commit
- [ ] `workflows/sprite/Sprite_SinglePose_V1_api.json` 본 PR 브랜치에 commit
- [ ] `pose_grid_1x1_{front,right,back,custom}.png` 4종 본 PR 브랜치에 commit
      (또는 ComfyUI `input/` 에 배치 후 경로 코멘트로 알림)
- [ ] PR 코멘트에 P0 검증 결과 PNG 1장 + 사용 ckpt/LoRA 파일명
- [ ] PR 코멘트에 P1 검증 결과 PNG 1장 + 사용 ckpt/LoRA 파일명

이후 멍멍이 registry/meta/tests 처리하고 공통 chore (not_for / recommend /
candidates) 마치고 ready for review 로 전환합니다.

---

## 9. 관련 링크

- 본 PR (draft): https://github.com/sunghere/asset-factory/pull/57
- 선행 스킬 PR (머지 대기): https://github.com/sunghere/sincerity-skills/pull/17
- 사고 이슈: http://127.0.0.1:3101/GGU/issues/GGU-663 (DocGGumi paperclip)
- NEXT.md 의 P0/P1/P2 항목: `~/workspace/asset-factory/NEXT.md` §"sprite/*
  카테고리 빈 칸"
- 베이스 워크플로우 (P0): `workflows/sprite/Sprite_Illustrious_Pro_V36_api_stage1.json`
- 베이스 워크플로우 (P1): `workflows/sprite/Sprite_Illustrious_PoseGuided_Alpha_V38_api_pixel_alpha.json`
- ComfyUI catalog: `curl http://192.168.50.225:8188/object_info`
- HANDOFF.md (프로젝트 전체): `~/workspace/asset-factory/HANDOFF.md`

---

_작성: 2026-05-04 · 멍멍 / Claude Code · 본 PR 의 commit 기준 갱신_
