# Catalog 데이터 흐름 — 도메인 문서

> **대상**: 본 프로젝트에 새로 합류하거나, 변형 추가 / catalog 응답 디버깅 /
> recommend 룰 변경 같이 *카탈로그 메타* 가 어디서 오는지 알아야 하는 사람.
> **분석 시점**: origin/main HEAD (PR #58 머지본 기준).
> **요약**: 모든 카탈로그 / 추천 / 검색 데이터는 **로컬 파일** 에서 온다.
> ComfyUI 서버는 *generate 시점* 에만 호출된다.

---

## 0. TL;DR

`/api/workflows/catalog`, `/api/workflows/recommend`, `/api/workflows/search`
세 endpoint 의 응답은 **두 종류의 로컬 파일** 을 합성한 결과다:

| 파일 | 책임 | catalog 응답 위치 |
|---|---|---|
| `workflows/registry.yml` | 변형 → 워크플로우 JSON 매핑, defaults, validation | `description`, `available`, `status`, `primary`, `file`, `outputs`, `defaults`, `validation` |
| `workflows/<category>/<variant>.meta.yaml` | 디스커버리 메타 (의도 / 사용 케이스 / 태그 / prompt_template) | `meta.intent`, `meta.use_cases`, `meta.not_for`, `meta.output_layout`, `meta.tags`, `meta.prompt_template` |

**ComfyUI 서버 (`192.168.50.225:8188`) 가 꺼져 있어도** catalog / recommend
/ search 는 200 OK. ComfyUI 는 `/api/workflows/generate` 호출 시 *워크플로우
JSON 을 enqueue* 할 때만 등장.

---

## 1. 디스크 레이아웃

```
asset-factory/
└── workflows/
    ├── registry.yml                          ← 매니페스트 (SSOT, 운영용)
    │
    ├── sprite/
    │   ├── pixel_alpha.meta.yaml             ← 디스커버리 메타 (사이드카)
    │   ├── Sprite_..._api_pixel_alpha.json   ← 실제 ComfyUI 워크플로우
    │   ├── hires.meta.yaml
    │   ├── Sprite_..._api_hires.json
    │   └── ... (변형마다 .meta.yaml + JSON 1쌍)
    │
    ├── illustration/
    │   ├── animagine_hires.meta.yaml
    │   ├── Illustration_..._animagine_hires.json
    │   └── ...
    │
    ├── pixel_bg/
    │   └── ...
    │
    └── icon/
        └── ...
```

**현재 사이드카 메타 파일 26개** (sprite 10, illustration 11, pixel_bg 4,
icon 1). 변형마다 *반드시 매칭되는 .meta.yaml 이 있어야 하는 건 아님* —
없으면 빈 dict 로 graceful degrade (forward-compat).

---

## 2. registry.yml 책임

**서버 운영에 필요한 정보** 만. 에이전트/사용자에게 보여줄 의도 메타는
여기에 *없다*.

```yaml
version: 1

presets:
  NEG_PIXEL_SPRITE: |
    (worst quality, low quality:1.4), ...
    floating sword, detached weapon, ...
  NEG_ILLUSTRATION: |
    ...

categories:
  sprite:
    description: |
      게임용 픽셀 캐릭터 스프라이트. V38 Alpha 가 메인 라인업이고, ...
    variants:
      pixel_alpha:
        description: "픽셀 그리드 + 투명배경 (게임 엔진용) ⭐"
        file: sprite/Sprite_..._api_pixel_alpha.json
        primary: true
        outputs:
          - { node_title: "Save Stage1",     label: stage1 }
          - { node_title: "Save Pixelized",  label: pixelized }
          - { node_title: "Save PixelAlpha", label: pixel_alpha, primary: true }
        validation:
          default: { max_colors: null, require_alpha: false }
          outputs:
            pixel_alpha: { max_colors: 128, require_alpha: true }
        defaults:
          steps: 30
          cfg: 6.5
          sampler: dpmpp_2m
          scheduler: karras
          width: 1280
          height: 640
          pose_image: pose_grid_1x3_mini_2.5h_1280x640.png
          controlnet_strength: 0.85
          negative_prompt: ${preset:NEG_PIXEL_SPRITE}
```

키 의미:
- **`file`**: 카테고리 디렉토리 기준 상대 경로의 ComfyUI API JSON. patcher
  가 이 JSON 의 노드를 `class_type` + `node_title` 로 찾아 patch.
- **`outputs[]`**: 워크플로우 안의 SaveImage 노드 라벨 매핑. `primary: true`
  가 cherry-pick UI 의 대표 슬롯.
- **`validation`**: 후처리 검증 정책 (max_colors / require_alpha). 변형 단위
  default + output 단위 override.
- **`defaults`**: prompt 외 모든 SD 파라미터. `${preset:NAME}` 토큰은 로드
  시점에 치환.
- **`status: needs_api_conversion`**: ComfyUI UI 포맷만 있고 API 포맷
  미생성 — `available: false` 로 노출되고 호출 차단.

> 정의 파일: `workflow_registry.py:737-751` (`_parse_variant_meta`),
> `workflow_registry.py:467-...` (`_load_sidecar_meta`).

---

## 3. *.meta.yaml 책임 (사이드카)

**에이전트/사용자 의사결정에 필요한 정보** 만. ComfyUI 호출에 0 영향.

```yaml
# workflows/sprite/pixel_alpha.meta.yaml
schema_version: 1

intent: |
  3-pose character sheet (1×3 grid, transparent BG) for 2D game engine import.

use_cases:
  - "RPG character with idle / walk-side / walk-front 3-pose set"
  - "Top-down RPG sprite atlas seed (one row of poses, alpha-cut)"
  - "Card-game character sprite with consistent design across 3 angles"

not_for:
  - "single character portrait — use illustration/animagine_hires"
  - "scene/background — use pixel_bg/*"
  - "logo or app icon — use icon/flat"
  - "character with varying scale/age/outfit between cells"

output_layout:
  kind: pose_grid          # single | pose_grid | tile_grid | character_sheet
  rows: 1
  cols: 3
  per_cell_size: [426, 640]
  alpha: true
  notes: |
    Output is a single 1280×640 PNG with alpha. Each cell is one pose;
    consumers split by `pose_image` template grid lines.

tags:
  - pixel-art
  - transparent-bg
  - pose-sheet
  - controlnet-pose
  - 1x3-grid
  - rpg-character
  - 게임-스프라이트
  - 픽셀-캐릭터

prompt_template:
  base_positive: |
    pixel_character_sprite, sprite, sprite sheet, (pixel art:1.5), white background,
    1x3 pose grid layout, same character three poses,
    consistent character design, sharp pixel edges, limited palette,
    centered character, no scenery, no background props,
    masterpiece, best quality, very aesthetic
  base_negative: |
    (worst quality, low quality:1.4), blurry, jpeg artifacts, deformed, ...
    floating sword, detached weapon, levitating sword, separated weapon, ...
  user_slot:
    label: subject
    description: |
      캐릭터 묘사만 (외형 / 복장 / 무기 / 액션). 스타일·구도·배경 묘사 금지 —
      base_positive 가 처리.
    examples:
      - "1girl, silver hair twin tails, navy school uniform"
      - "1boy, brown spiky hair, blue tunic, leather belt with sword"
    required: true
    min_chars: 8
    max_chars: 400
  injection_rule: "{base_positive}, {subject}"
```

키 의미:
- **`intent`**: 한 줄 의도. recommend 룰 가산 +0.4.
- **`use_cases[]`**: 매칭 시 +0.15 (max +0.45).
- **`not_for[]`**: 매칭 시 −0.5 페널티 (강함). 또한 `not_for_warnings` 로
  응답에 노출.
- **`output_layout`**: 최종 이미지의 *그림 구성* — 변형 선택의 핵심.
  `kind` ∈ {`single`, `pose_grid`, `tile_grid`, `character_sheet`}.
- **`tags[]`**: search endpoint 의 정확 매칭 + recommend 가산 +0.1 (max +0.3).
- **`prompt_template`**: subject-injection 모드의 base 프롬프트 + user_slot.
  `base_negative` 는 `registry.yml` preset 과 동일하게 두는 컨벤션 (NEG_PIXEL_SPRITE).
- **`schema_version`**: 미스매치 시 즉시 raise (forward-compat 가드).

> 정의 파일: `workflow_registry.py:467-535` (`_load_sidecar_meta`,
> `_parse_variant_meta`).

---

## 4. 부팅 시 로딩 흐름

```
1. server 부팅 시 1회:
   workflow_registry = WorkflowRegistry(root="workflows/")
       │
       ├─► _load_yaml("workflows/registry.yml")
       │     - presets 치환 ($\{preset:NAME\} → 본문)
       │     - 카테고리 / 변형 트리 빌드
       │
       └─► 각 variant 마다:
             ├─► _load_sidecar_meta(category, name)
             │     = workflows/<category>/<name>.meta.yaml 로드
             │     (파일 없으면 빈 dict)
             │
             ├─► _parse_variant_meta(raw)
             │     = dict → VariantMetaSpec dataclass
             │
             └─► _build_input_labels(...)
                   = LoadImage 노드의 _meta.title 자동 추출 +
                     YAML override 머지

2. 결과: self._categories[name].variants[vname]
   - dataclass (frozen)
   - 메모리에 영구 보관 (서버 라이프사이클 동안)
   - REST 호출 시 in-memory 객체에서 직렬화
```

**파일 변경 후 핫 리로드 없음** — `./run-dev.sh restart` 필요.

---

## 5. REST endpoint 별 데이터 사용

### `GET /api/workflows/catalog`

```python
# server.py:1954
async def workflows_catalog():
    return workflow_registry.to_catalog()
```

`to_catalog()` (workflow_registry.py:314) 가 트리 전체를 dict 로 직렬화:
```python
{
    "version": 2,                    # meta 가 추가된 schema (v1 → v2 bump)
    "categories": {
        "sprite": {
            "description": "...",   # registry.yml 에서
            "primary_variant": "pixel_alpha",
            "variants": {
                "pixel_alpha": {
                    "description": "픽셀 그리드 + 투명배경 ⭐",  # registry.yml
                    "available": True,
                    "status": "ready",
                    "primary": True,
                    "file": "sprite/Sprite_..._api_pixel_alpha.json",
                    "has_file": True,
                    "outputs": [...],
                    "defaults": {...},
                    "input_labels": [...],
                    "meta": {                                   # *.meta.yaml 에서
                        "intent": "...",
                        "use_cases": [...],
                        "not_for": [...],
                        "output_layout": {...},
                        "tags": [...],
                        "prompt_template": {...},
                    }
                }
            }
        }
    }
}
```

### `POST /api/workflows/recommend`

```python
# server.py:1981
async def workflows_recommend(request: WorkflowRecommendRequest):
    candidates = recommend_variants(workflow_registry, query=..., top=...)
    return {
        "query": ...,
        "candidates": [c.to_dict() for c in candidates],
        "scoring_method": "rule",   # 미래 임베딩 매칭과 구분
    }
```

`recommend_variants` (recommendations.py) 의 룰:
- query 토큰화 → 각 variant 의 `meta.intent` / `use_cases` / `tags` / `not_for`
  토큰과 매칭
- intent 매칭 → +0.4
- use_cases 매칭 1개당 +0.15 (cap +0.45)
- tags 매칭 1개당 +0.1 (cap +0.3)
- not_for 매칭 1개당 −0.5 (페널티 강함, 클램프 후 음수면 0)
- 0.0–1.0 클램프

응답의 `not_for_warnings` 가 비어있지 않으면 *경고 같이 표시 권장* —
점수 높아도 오선택 가능 (예: "scenery" query 인데 캐릭터 변형이 점수 높음).

> Phase 2 (변형 30+) 임베딩 매칭은 별도 PR. 현재 룰 기반은 한국어 / 짧은
> query 에서 한계 있음 — SKILL `asset-factory-api` Pitfall #16 참조.

### `GET /api/workflows/search`

```python
# server.py:2011
async def workflows_search(tag, not_, include_unavailable):
    matches = search_variants(workflow_registry, must_tags=tag, must_not_tags=not_)
    return {"filters": {...}, "matches": [...]}
```

`search_variants` 는 `meta.tags` 정확 매칭 (AND, AND-NOT). 점수 없음 —
사용자가 정확한 tag 이름을 알 때의 빠른 색인.

---

## 6. ComfyUI 서버는 *언제* 호출되는가

**오직 `/api/workflows/generate` 시점에만**:

```
POST /api/workflows/generate
  │
  ├─► server.py 가 workflow_registry 에서 variant 메타 로드
  ├─► workflows/<category>/<file>.json 을 디스크에서 읽음
  ├─► workflow_patcher 가 prompt / seed / pose_image 등 patch
  └─► ComfyUI (192.168.50.225:8188) 의 /prompt endpoint 에 enqueue

POST /api/workflows/inputs (이미지 업로드)
  │
  └─► ComfyUI 의 /upload/image endpoint 에 멀티파트 업로드
```

즉 **ComfyUI 가 죽어도**:
- catalog / recommend / search → 정상 응답 (200)
- generate / inputs → 실패 (502 또는 connection error)

운영자 측면: catalog 가 안 보이면 *서버* 문제 (workflow_registry 파싱 실패),
generate 가 안 되면 *ComfyUI 또는 네트워크* 문제.

---

## 7. 신규 변형 추가 체크리스트 (3개 파일)

```
1. workflows/<category>/<variant>_api.json     ← ComfyUI 워크플로우 (API Format)
2. workflows/<category>/<variant>.meta.yaml    ← 디스커버리 메타
3. workflows/registry.yml 의 entry 추가        ← 매핑
```

빠뜨리면:
- `.json` 누락 → `available: false`, `status: needs_api_conversion`
- `.meta.yaml` 누락 → catalog 응답에 `meta` 가 빈 dict → recommend 가 점수
  못 매김 → 사용자에게 변형이 *보이긴 하지만 추천되지 않음*
- `registry.yml` entry 누락 → catalog 에 등장 안 함 (변형이 없는 것과 동일)

---

## 8. 디버깅 시 SSOT

증상 → 어디 보나:

| 증상 | 원천 |
|---|---|
| catalog 응답에 변형이 안 보임 | `registry.yml` 의 `categories.<cat>.variants.<v>` |
| `available: false` | `registry.yml` 의 `status` + `file` 경로의 디스크 존재 |
| `meta` 가 빈 dict | `workflows/<cat>/<v>.meta.yaml` 파일 존재 + `schema_version: 1` |
| recommend 가 엉뚱한 변형 추천 | `meta.intent` / `use_cases` / `tags` / `not_for` 본문 |
| `not_for_warnings` 가 비어있는데 결과 엉뚱 | 카탈로그 빈 칸 (해당 의도의 변형 자체가 없음) |
| generate 가 401 / 410 / 502 | server 인증 / endpoint deprecation / ComfyUI 연결 |

---

## 9. 관련 코드

- `workflow_registry.py` — 로딩 + 파싱 + `to_catalog()`. 902 lines.
- `recommendations.py` — recommend / search 룰 구현. 토큰화 + 스코어링.
- `server.py:1954-2050` — 3개 endpoint 핸들러 (10여 줄씩). 비즈니스 로직은
  모두 위 두 모듈에.
- `workflow_patcher.py` — `class_type` + `_meta.title` 기반 노드 검색
  (registry 가 워크플로우 JSON 의 노드 ID 변경에 강한 이유).
- `workflows/registry.yml` 헤더 코멘트 — 매니페스트 형식 + `${preset}` 토큰
  + `status: needs_api_conversion` 의미 등.

## 10. 관련 SKILL / 문서

- `sincerity-skills/asset-factory-api` — 에이전트 행동 가이드. 본 도메인
  지식이 *왜* 필요한지의 컨텍스트 (4-step 의사결정 / Pitfalls).
- `references/catalog-and-meta.md` (skill 안) — catalog 응답 jsonc schema.
- `docs/handoff/sprite-single-variants*.md` — 신규 변형 추가 작업 핸드오프.
