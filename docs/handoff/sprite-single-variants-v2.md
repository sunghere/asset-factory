# 핸드오프 v2 — sprite/* 단일 layout 변형 시리즈 (P0/P1)

> **본 문서는 self-contained — 다른 문서 안 읽어도 작업 가능합니다.**
>
> **대상**: ComfyUI 워크플로우 작업자 (원격지 — `192.168.50.225:8188` 접근
> 가능한 분).
> **요청자**: 멍멍 (Sunghere).
> **트리거**: DocGGumi `GGU-663 [FF v0 Spike] crop_berry (64×64)` 사고.
> **PR**: https://github.com/sunghere/asset-factory/pull/57 (draft).
> **연락처**: PR 코멘트 또는 멍멍 직접.
>
> **v1 → v2 변경**: meta.yaml 책임 명시, registry.yml entry 명시, GAP
> 체크리스트 통합, 작업자 vs 코드측 분담 표 갱신.

---

## 0. 한 줄 요약

`sprite/*` 카테고리에 **단일 layout** 변형 2종 (`pixel_item`, `single_pose`)
을 추가합니다. 작업자가 만들 산출물은 **워크플로우 JSON 2개 + pose grid PNG
4개 + 검증 결과 PNG 2장**. 메타 / registry / 테스트는 코드측 (멍멍) 이
처리합니다.

---

## 1. 사고 컨텍스트 (왜 이 작업이 필요한가)

DocGGumi `GGU-663` 의뢰는 *64×64 단일 픽셀 berry bush (캐릭터 아닌 식물
오브젝트) + 알파 보존* 인데, Asset Design Relay 가 `sprite/pixel_alpha`
변형을 호출 → **1280×640 의 1×3 캐릭터 포즈 시트 4장** 이 생성됨.

**원인**: `sprite/*` 메인 라인업 7종 (`pixel_alpha`/`hires`/`rembg_alpha`/
`stage1`/`full`/`v37_pixel`/`v37_full`) 이 *모두* `pose_grid_1x3_*.png` 를
ControlNet 으로 강제. 따라서:

- *단일* 픽셀 오브젝트 (작물·아이템·소품) + 알파 → 갈 곳이 없음
- *단일* 캐릭터 1장 (1×3 시트 불필요) + 알파 → 갈 곳이 없음

**선행 보강**: [`sincerity-skills#17`](https://github.com/sunghere/sincerity-skills/pull/17)
머지 — 스킬 가이드에 "단일 오브젝트 sprite/* 절대 금지" 가드 추가됐지만,
*행동 가이드* 만으로는 갈 곳을 만들 수 없음. 본 작업은 *카탈로그 빈 칸 자체*
를 메우는 것.

---

## 2. 카탈로그 데이터 구조 (작업 전 알아야 할 것)

> 자세한 분석은 `docs/domain/catalog-data-flow.md` 참조. 작업에 필요한
> 부분만 여기 요약.

신규 변형 1개 추가 시 **반드시 만들어야 할 파일 3개**:

```
1. workflows/<category>/<variant>_api.json    ← ComfyUI 워크플로우 (API Format)
2. workflows/<category>/<variant>.meta.yaml   ← 디스커버리 메타 (의도/사용 케이스/태그/prompt 템플릿)
3. workflows/registry.yml entry               ← 매핑 (file 경로, defaults, validation)
```

### 책임 분담

| 파일 | 만드는 사람 | 이유 |
|---|---|---|
| `*_api.json` | **워크플로우 작업자** | ComfyUI UI 에서 시각적으로 작성 후 "Save (API Format)" export. 노드 ID/connection/latent 흐름은 ComfyUI 에서만 검증 가능 |
| `pose_grid_1x1_*.png` (P1만) | **워크플로우 작업자** | 단일 stick figure 4종. ComfyUI 의 input 디렉토리 또는 pose 자산 디렉토리에 배치 |
| 검증 결과 PNG (P0/P1 각 1장) | **워크플로우 작업자** | 실 ComfyUI 호출 결과로 의도 일치 확인. PR 코멘트에 첨부 |
| `*.meta.yaml` | **코드측 (멍멍)** | intent/use_cases/not_for 같은 *비즈니스 메타* 는 사고 회고 컨텍스트 + asset-factory 카탈로그 전체와의 정합성 필요. 워크플로우 작업자보다 코드측 컨텍스트가 적합 |
| `registry.yml` entry | **코드측 (멍멍)** | YAML 형식 + preset 토큰 + validation 정책 + outputs 라벨 매핑 — JSON 도착 후 *코드측 검증과 동시에* 작성하는 게 일관 |
| 회귀 테스트 (catalog/recommend) | **코드측 (멍멍)** | tests/test_workflow_endpoints.py + tests/test_recommendations.py 패턴 |

---

## 3. P0 — `sprite/pixel_item` 워크플로우 JSON

### 의도
캐릭터 아닌 단일 픽셀 오브젝트 + 알파. 작물·아이템·소품·식물·음식·무기
단품 전용. GGU-663 형제 5장 (crop_berry, crop_wheat, coin_gold 등) 의 정확한
타겟.

### 베이스
**`workflows/sprite/Sprite_Illustrious_Pro_V36_api_stage1.json`** (9 nodes,
ControlNet 없음, 단일 layout). 여기에 V38 의 알파 노드 1개 추가 = 약 10
nodes.

### 구조 (예상)
```
CheckpointLoaderSimple → LoraLoader ×2
   → CLIPTextEncode ×2 (positive / negative)
   → EmptyLatentImage (1024×1024)
   → KSampler → VAEDecode
   → Image Remove Background (Alpha)   ← V38 에서 가져옴
   → SaveImage
```

### 파라미터
- 해상도: **1024×1024** (64×64 다운샘플 시 raw 데이터 풍부)
- steps: 30, cfg: 6.5, sampler: dpmpp_2m, scheduler: karras (V36 동일)
- ckpt: V36 Pro stage1 과 동일한 픽셀아트 SDXL ckpt
- LoRA: V36 Pro stage1 의 슬롯 2개 재사용

### prompt 슬롯 (코드측 meta.yaml 에서 주입할 base — 워크플로우 JSON 의 CLIPTextEncode 와 일치 필수)

**positive 노드 의 text**:
```
pixel art, single object, transparent background, centered,
sharp pixel edges, limited palette, no scenery, no character,
masterpiece, best quality, very aesthetic
```

**negative 노드 의 text**:
```
(worst quality, low quality:1.4), blurry, jpeg artifacts, deformed,
watermark, text, signature, photorealistic, 3d, realistic, photo,
smooth shading, anti-aliasing, gradient background, complex background,
1girl, 1boy, person, character, multiple poses, 1x3 grid,
character sheet, multiple objects, scenery
```

> ⚠️ negative 끝부분의 `1girl, 1boy, person, character, multiple poses,
> 1x3 grid, character sheet` 는 **필수**. SDXL 이 학습된 패턴 (sprite =
> 1×3 grid) 으로 회귀하는 걸 막는 핵심.

### 검증 케이스 (작업자가 PR 코멘트에 결과 PNG 1장 첨부)
```
positive: small berry bush, red and blue berries, lush green leaves,
          fantasy farm pixel art, transparent background, centered,
          sharp pixel edges, limited palette, no character
negative: (위 negative)
seed: 42
```
기대:
- ✅ berry bush 1개가 중앙
- ✅ 배경 알파 (PNG-32)
- ❌ 사람/캐릭터/포즈 시트 *0개*
- ✅ 픽셀 톤 유지

### 산출물 파일명 (PR 브랜치에 commit)
```
workflows/sprite/Sprite_PixelItem_V1_api.json
```

---

## 4. P1 — `sprite/single_pose` 워크플로우 JSON + pose grid PNG 4종

### 의도
캐릭터 1장 + 알파. 1×3 시트가 필요 없는 단일 캐릭터 의뢰용.

### 베이스
**`workflows/sprite/Sprite_Illustrious_PoseGuided_Alpha_V38_api_pixel_alpha.json`**
(17 nodes — 거의 그대로 사용). **차이점은 `LoadImage` 가 가리키는 pose
PNG 가 1×3 grid 가 아닌 단일 stick figure** 라는 것뿐.

### 구조 (V38 pixel_alpha 와 동일, 해상도만 변경)
```
CheckpointLoaderSimple → LoraLoader ×2
   → CLIPTextEncode ×2
   → LoadImage (단일 stick figure PNG)   ← 여기만 다름
   → ControlNetLoader → ControlNetApply
   → EmptyLatentImage (640×640 또는 1024×640 — 단일 셀 사이즈)
   → KSampler → VAEDecode
   → ImageScale ×2 (pixelize)
   → Image Remove Background (Alpha)
   → SaveImage ×3 (stage1 / pixelized / pixel_alpha)
```

해상도 변경: V38 의 `EmptyLatentImage` 1280×640 → **640×640** (단일 셀).

### pose grid PNG 신규 4종
ComfyUI 의 `input/` 디렉토리 (또는 asset-factory 가 사용하는 pose 디렉토리)
에 배치 + PR 브랜치에 commit.

| 파일명 | 내용 | 사이즈 |
|---|---|---|
| `pose_grid_1x1_front.png` | 정면 stick figure 1개 | 640×640 |
| `pose_grid_1x1_right.png` | 우측 옆모습 stick figure 1개 | 640×640 |
| `pose_grid_1x1_back.png` | 뒷모습 stick figure 1개 | 640×640 |
| `pose_grid_1x1_custom.png` | (placeholder — 사용자 업로드용) | 640×640 |

작성 방법: V38 의 `pose_grid_1x3_mini_2.5h_1280x640.png` 셀 1개 잘라내거나,
OpenPose 에디터로 새로 그려도 OK. 핵심은 **stick figure 가 프레임 중앙 +
등신 일관성** (V38 default 가 2.5h mini chibi 라 동일 등신 권장).

### prompt 슬롯
**positive 노드 의 text**:
```
pixel_character_sprite, sprite, (pixel art:1.5), white background,
single character, single pose, consistent character design,
sharp pixel edges, limited palette, centered character,
no scenery, no background props,
masterpiece, best quality, very aesthetic
```

**negative 노드 의 text** (V38 pixel_alpha 와 동일 + 1×3 차단):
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

### 검증 케이스
```
positive: 1girl, silver hair twin tails, navy school uniform,
          holding a notebook, fantasy pixel art, transparent background
pose_image: pose_grid_1x1_front.png
seed: 42
```
기대:
- ✅ 캐릭터 *1명* (1×3 시트가 아닌 단일)
- ✅ 정면 자세
- ✅ 알파 배경
- ✅ V38 pixel_alpha 의 시각적 톤과 동일

### 산출물 파일명
```
workflows/sprite/Sprite_SinglePose_V1_api.json
workflows/sprite/pose_grid_1x1_front.png
workflows/sprite/pose_grid_1x1_right.png
workflows/sprite/pose_grid_1x1_back.png
workflows/sprite/pose_grid_1x1_custom.png
```
> pose PNG 의 정확한 디렉토리는 ComfyUI 의 input 경로 확인 후 결정 가능
> (멍멍 측에서 정합성 점검 후 안내).

---

## 5. 인프라 정보

### ComfyUI 서버
- 호스트: `192.168.50.225:8188` (LAN 내 Windows 머신, RTX 4080 SUPER)
- 노드 카탈로그: `curl http://192.168.50.225:8188/object_info`
- 사용 가능 ckpt/LoRA: `/object_info` 응답의 `CheckpointLoaderSimple` /
  `LoraLoader`

### Asset Factory 서버
- 호스트: Mac mini `yoons-macmini`
- 본체: `127.0.0.1:8000` (loopback only)
- LAN 포워더: `yoons-macmini:8001 → 8000`
- 워크플로우 디렉토리: `~/workspace/asset-factory/workflows/sprite/`

### 산출물 commit 방법

**Option A (권장)** — 직접 commit:
```bash
git clone https://github.com/sunghere/asset-factory.git
cd asset-factory
git checkout feat/sprite-single-variants

# 산출물 배치
cp Sprite_PixelItem_V1_api.json    workflows/sprite/
cp Sprite_SinglePose_V1_api.json   workflows/sprite/
cp pose_grid_1x1_*.png             workflows/sprite/

git add -A
git commit -m "feat(workflow): sprite/pixel_item + sprite/single_pose JSON + pose 1x1 grid PNG 4종"
git push
```

**Option B** — 파일만 zip / Drive / 직접 첨부 후 멍멍이 commit.

---

## 6. 작업자 / 코드측 분담 표

| Phase | 작업 | 담당 | 상태 |
|---|---|---|---|
| 추적 | NEXT.md 트래킹 + draft PR | 멍멍 | 🟢 완료 |
| 스킬 가드 | sincerity-skills#17 | 멍멍 | 🟢 머지 |
| 도메인 문서 | `docs/domain/catalog-data-flow.md` | 멍멍 | 🟢 완료 |
| **P0 워크플로우 JSON** | `Sprite_PixelItem_V1_api.json` | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P0 검증** | berry bush 결과 PNG | **워크플로우 작업자** | 🔴 본 핸드오프 |
| P0 meta.yaml | `sprite/pixel_item.meta.yaml` | 멍멍 | 🟡 JSON 도착 후 |
| P0 registry entry | `registry.yml` 의 sprite.variants.pixel_item | 멍멍 | 🟡 JSON 도착 후 |
| P0 회귀 테스트 | catalog 노출 + recommend 매칭 | 멍멍 | 🟡 JSON 도착 후 |
| **P1 워크플로우 JSON** | `Sprite_SinglePose_V1_api.json` | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P1 pose grid PNG** | `pose_grid_1x1_{front,right,back,custom}.png` | **워크플로우 작업자** | 🔴 본 핸드오프 |
| **P1 검증** | 1girl 결과 PNG | **워크플로우 작업자** | 🔴 본 핸드오프 |
| P1 meta.yaml | `sprite/single_pose.meta.yaml` | 멍멍 | 🟡 JSON 도착 후 |
| P1 registry entry | `registry.yml` 의 sprite.variants.single_pose | 멍멍 | 🟡 JSON 도착 후 |
| P1 회귀 테스트 | 동상 | 멍멍 | 🟡 JSON 도착 후 |
| 공통 chore 1 | 기존 sprite/* 6종 `not_for` 보강 | 멍멍 | 🟡 P0/P1 머지 직전 |
| 공통 chore 2 | `recommendations.py` 룰 보강 | 멍멍 | 🟡 P0/P1 머지 직전 |
| 공통 chore 3 | CLI default candidates 4 → 8 | 멍멍 | 🟡 P0/P1 머지 직전 |

> 🔴 = 워크플로우 작업자, 🟡 = JSON 도착 후 멍멍 처리, 🟢 = 완료

---

## 7. FAQ

**Q. V36 Pro stage1 의 ckpt/LoRA 가 픽셀 *오브젝트* 에도 잘 맞나요?**
A. 캐릭터 학습 비중이 높지만, negative 의 캐릭터 차단 키워드 + positive 의
`single object, no character` 로 회피 가능. 결과 톤이 부족하면 *비-캐릭터
픽셀아트 LoRA* 로 swap 검토 — 결과 보고 결정.

**Q. pose_grid_1x1_*.png 의 정확한 사이즈는?**
A. V38 의 `pose_grid_1x3_mini_2.5h_1280x640.png` 가 1280×640 (셀당 426×640)
이므로 단일 셀 기준 **640×640** 권장.

**Q. ComfyUI "Save (API Format)" 으로 export 한 JSON 형식이 맞나요?**
A. 네. 기존 `workflows/sprite/*_api*.json` 모두 API Format. UI Format 의
`workflow.json` 은 별 양식이라 사용 불가 — *반드시 API Format*.

**Q. 검증 호출 PNG 는 어디에 첨부?**
A. PR #57 코멘트에 drag-drop. GitHub 자동 호스팅.

**Q. meta.yaml 도 같이 만들어주나요?**
A. **아니요** — 멍멍이 만듭니다. 작업자는 워크플로우 JSON + pose PNG +
검증 결과만 처리.

**Q. 사용한 ckpt/LoRA 파일명을 어떻게 알리나요?**
A. PR 코멘트에 한 줄 — `ckpt: <name>, lora1: <name>:<weight>, lora2:
<name>:<weight>` 형식. 멍멍이 registry.yml 의 defaults / validation 작성에
사용.

---

## 8. 완료 정의 (Done — 워크플로우 작업자 측)

작업자가 다음 모두 만족하면 본 핸드오프 완료. 이후 멍멍이 meta/registry/
tests 처리하고 ready for review 전환.

- [ ] `workflows/sprite/Sprite_PixelItem_V1_api.json` PR 브랜치에 commit
- [ ] `workflows/sprite/Sprite_SinglePose_V1_api.json` PR 브랜치에 commit
- [ ] `workflows/sprite/pose_grid_1x1_{front,right,back,custom}.png` 4종
      PR 브랜치에 commit (또는 ComfyUI input 디렉토리 경로 코멘트로 알림)
- [ ] PR 코멘트에 P0 검증 결과 PNG 1장 + 사용 ckpt/LoRA 파일명
- [ ] PR 코멘트에 P1 검증 결과 PNG 1장 + 사용 ckpt/LoRA 파일명

---

## 9. 관련 링크

- 본 PR (draft): https://github.com/sunghere/asset-factory/pull/57
- 선행 스킬 PR (머지됨): https://github.com/sunghere/sincerity-skills/pull/17
- 사고 이슈: http://yoons-macmini:3101/GGU/issues/GGU-663
- 도메인 문서: `docs/domain/catalog-data-flow.md` (본 PR)
- v1 핸드오프 (참고용): `docs/handoff/sprite-single-variants.md`
- 베이스 워크플로우 (P0): `workflows/sprite/Sprite_Illustrious_Pro_V36_api_stage1.json`
- 베이스 워크플로우 (P1): `workflows/sprite/Sprite_Illustrious_PoseGuided_Alpha_V38_api_pixel_alpha.json`
- ComfyUI catalog: `curl http://192.168.50.225:8188/object_info`

---

_v2 작성: 2026-05-04 · 멍멍 / Claude Code · self-contained — 다른 문서 안
읽어도 작업 가능_
