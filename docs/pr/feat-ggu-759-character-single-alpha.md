# GGU-759 — sprite/character_single_alpha 변형 + anchor lock validation

## 한 줄 요약

캐릭터 sprite calibration 전용 256×256 단일 포즈 + 알파 변형 (`sprite/character_single_alpha`)
신규 등록 + GGU-758 anchor lock 규격 validator. Backend Engineer 에이전트가 진행한
GGU-759 작업의 결과물을 main 으로 정합.

## 배경

origin/main 에 PR #57 (sprite/{pixel_item, single_pose} 단일 layout 변형) 이 머지된
상태에서, Backend Engineer 에이전트가 별도 라인업 — character sprite calibration 전용
256×256 변형 — 을 GGU-758/759 회고로 진행. base 가 PR #57 머지 *이전* 이라 origin/main
과 `workflows/registry.yml` 의 sprite 카테고리 부분에서 conflict 발생 → 본 PR 로 정합.

## 변경

### `workflows/sprite/Sprite_Illustrious_CharacterSingle_Alpha_V39_api_single_alpha.json` (신규)

256×256 ComfyUI API workflow (11 nodes):
- checkpoint: hyphoria_v002
- LoRAs: pixel_character_sprite_illustrious + pixelart_up
- Rembg alpha
- Save: Stage1 + Alpha (primary)
- SHA-256: `1f729710cc66da163b21b629eb101f3d6e1f2db27a74d5e19101122a188fc23a`

### `workflows/sprite/character_single_alpha.meta.yaml` (신규)

- `output_layout.kind=single`, `per_cell_size=[256,256]`, `alpha=true`
- `not_for: pose_grid` 명시 (GGU-758/759 `single_pose` 와 의도 구분)
- `prompt_template`: single character, white background, anchor lock 기준

### `workflows/registry.yml`

`sprite/character_single_alpha` 변형 등록:
- `single_pose` 와 명확히 다른 라인 — 256×256 정사각, anchor lock 표준, no controlnet
- `status: ready`, `negative_prompt: ${preset:NEG_PIXEL_SPRITE}`
- conflict resolution: PR #57 의 `pixel_item` / `single_pose` 두 변형 *뒤* 에 위치,
  GGU-759 의 `character_single_alpha` 가 별도 라인으로 공존

### `validator.py`

- `AnchorLockResult` dataclass 추가
- `validate_anchor_lock()` 함수 추가 — GGU-758 anchor lock 규격:
  - 캔버스 256×256
  - bbox 긴 변 ≤ 224px
  - center_x ≈ 128 (±4px)
  - bbox_bottom ≈ 240 (±8px)
- `check_anchor_center_consistency()` — 5-sample bbox center 편차 ≤ 4px

### tests

- `tests/test_validator_unit.py`: anchor lock 10종 신규
- `tests/test_validation_policy.py`: `character_single_alpha` 레지스트리 등록 1종

## 정합성 / 사고 가드

- `single_pose` vs `character_single_alpha` 의 의도 구분이 코드 (registry 의 별도 변형
  + validator 의 anchor lock) 와 메타 (`not_for` + 주석) 양쪽에 박힘.
- `recommend` 에서 잘못 라우팅되지 않도록 description 의 ⭐ 마커 + "calibration 전용"
  키워드로 변별.

## 검증

```
ruff check .                                               → All checks passed!
pytest --ignore=tests/test_generator_comfyui.py -q          → 517 passed
```

## scope 밖 / 후속

- `pose_extract` 같은 utility 의 anchor lock 적용 여부 — GGU-760 트랙
- character calibration 시리즈 (V40 등 차세대) — 별 PR

## 작업 출처

Backend Engineer 에이전트 (`7a9a8565`) 가 진행한 GGU-758 + GGU-759 작업의 결과물을
정상 PR 사이클에 정합. 원본 author commit:

- `18f4cf0` feat: add sprite/character_single_alpha variant + anchor lock validation
- `c9dcbf3` feat: wire character_single_alpha workflow JSON + flip status ready

(본 PR 의 cherry-pick: `b75ecb0` + `dc17c64` — 같은 변경, origin/main rebase 정합)
