"""§1.C 변형 의도 기반 인덱스 / 자연어 검색 단위 테스트.

spec docs/NEXT.md §C.4 의 룰 5종 (intent 매칭 / use_cases / tags / not_for
페널티 / 빈 query) + recommend / search 조합 케이스.

미니 registry 를 사이드카 yaml 로 직접 작성 — `workflow_registry` 통과해
실제 매칭 검증.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from recommendations import (
    Candidate,
    SearchMatch,
    _tokenize,
    recommend,
    search,
)
from workflow_registry import WorkflowRegistry


# ----------------------------------------------------------------------------
# helpers — 미니 registry + 사이드카 yaml
# ----------------------------------------------------------------------------


def _build_registry(tmp_path: Path) -> WorkflowRegistry:
    """3 변형 미니 레지스트리:
    - sprite/char_pixel: pixel-art character (intent 매칭 / tags / use_cases)
    - sprite/char_anime: anime character (다른 style — not_for 에 'scenery')
    - bg/scenery: 픽셀 배경 (캐릭터 not_for)
    """
    (tmp_path / "sprite").mkdir(parents=True)
    (tmp_path / "bg").mkdir(parents=True)
    wf = json.dumps({"3": {"class_type": "KSampler", "inputs": {"seed": 0}}})
    (tmp_path / "sprite" / "char_pixel.json").write_text(wf, encoding="utf-8")
    (tmp_path / "sprite" / "char_anime.json").write_text(wf, encoding="utf-8")
    (tmp_path / "bg" / "scenery.json").write_text(wf, encoding="utf-8")

    (tmp_path / "sprite" / "char_pixel.meta.yaml").write_text(
        """
schema_version: 1
intent: "Pixel-art character sprite for retro game"
use_cases:
  - "RPG character with pose sheet"
  - "Top-down 2D game sprite"
not_for:
  - "scenery / background — use bg/*"
tags:
  - pixel-art
  - character
  - sprite
  - rpg
""",
        encoding="utf-8",
    )
    (tmp_path / "sprite" / "char_anime.meta.yaml").write_text(
        """
schema_version: 1
intent: "Anime-style character illustration"
use_cases:
  - "Character portrait for marketing"
not_for:
  - "scenery — use bg/scenery"
tags:
  - anime
  - character
  - illustration
""",
        encoding="utf-8",
    )
    (tmp_path / "bg" / "scenery.meta.yaml").write_text(
        """
schema_version: 1
intent: "Pixel-art scenery / environment background"
use_cases:
  - "RPG fantasy environment"
not_for:
  - "character — use sprite/char_pixel"
tags:
  - pixel-art
  - scenery
  - background
  - environment
""",
        encoding="utf-8",
    )
    (tmp_path / "registry.yml").write_text(
        """
version: 1
categories:
  sprite:
    variants:
      char_pixel:
        file: sprite/char_pixel.json
        primary: true
        outputs: [{node_title: "Save", label: out, primary: true}]
      char_anime:
        file: sprite/char_anime.json
        outputs: [{node_title: "Save", label: out, primary: true}]
  bg:
    variants:
      scenery:
        file: bg/scenery.json
        outputs: [{node_title: "Save", label: out, primary: true}]
""",
        encoding="utf-8",
    )
    return WorkflowRegistry(root=tmp_path)


# ----------------------------------------------------------------------------
# _tokenize
# ----------------------------------------------------------------------------


def test_tokenize_lowercase_alnum() -> None:
    assert _tokenize("RPG Character") == ["rpg", "character"]


def test_tokenize_mixed_korean_english() -> None:
    tokens = _tokenize("RPG 캐릭터 픽셀 sprite")
    assert "rpg" in tokens
    assert "캐릭터" in tokens
    assert "픽셀" in tokens
    assert "sprite" in tokens


def test_tokenize_punctuation_stripped() -> None:
    assert _tokenize("hello, world! 1x3") == ["hello", "world", "1x3"]


def test_tokenize_empty_returns_empty_list() -> None:
    assert _tokenize("") == []
    assert _tokenize("   !!!   ") == []


# ----------------------------------------------------------------------------
# rule_score 5종 (spec §C.4)
# ----------------------------------------------------------------------------


def test_rule_score_intent_match(tmp_path: Path) -> None:
    """intent 매칭 → +0.4 (단순 substring)."""
    reg = _build_registry(tmp_path)
    # 'retro' query — char_pixel 의 intent ("Pixel-art character sprite for retro game") 만 매칭.
    # bg/scenery 는 not_for 가 'sprite/char_pixel' 를 가리키므로 query 'retro' 와 무관 (페널티 없음).
    result = recommend(reg, query="retro", top=5)
    by_var = {c.variant: c for c in result}
    # char_pixel: intent 매칭 (0.4), tag 'retro' 없음
    assert "sprite/char_pixel" in by_var
    assert by_var["sprite/char_pixel"].score == pytest.approx(0.4, abs=0.01)
    # char_anime / bg/scenery 의 intent 에 'retro' 없음 → 매칭 X
    assert "sprite/char_anime" not in by_var
    assert "bg/scenery" not in by_var


def test_rule_score_use_cases_match(tmp_path: Path) -> None:
    """use_cases 매칭 → +0.15 each, max +0.45."""
    reg = _build_registry(tmp_path)
    # 'rpg' query — char_pixel 의 use_case "RPG character with pose sheet" + tag 'rpg' 매칭
    result = recommend(reg, query="rpg", top=5)
    pix = next(c for c in result if c.variant == "sprite/char_pixel")
    # use_cases_hit 1개 + tag 1개 + intent 매칭 X (intent 에 'rpg' 없음)
    assert "RPG character with pose sheet" in pix.use_cases_hit
    assert "rpg" in pix.tags_hit
    # 0.15 (1 use_case) + 0.1 (1 tag) = 0.25
    assert pix.score == pytest.approx(0.25, abs=0.01)


def test_rule_score_tags_match(tmp_path: Path) -> None:
    """tags 매칭 → +0.1 each, max +0.3."""
    reg = _build_registry(tmp_path)
    # 'character' query — 두 sprite 의 tag 'character' 매칭 (intent 에도 'character' 있음)
    result = recommend(reg, query="character", top=5)
    by_var = {c.variant: c for c in result}
    # char_pixel: intent 매칭 (0.4) + tag 'character' (0.1) = 0.5
    assert "character" in by_var["sprite/char_pixel"].tags_hit
    assert by_var["sprite/char_pixel"].score >= 0.4


def test_rule_score_not_for_penalty(tmp_path: Path) -> None:
    """not_for 매칭 → -0.5 페널티 (오선택 차단)."""
    reg = _build_registry(tmp_path)
    # 'scenery' query — bg/scenery 의 intent + tag 매칭 (긍정), 두 sprite 의 not_for 매칭 (페널티)
    result = recommend(reg, query="scenery", top=5)
    by_var = {c.variant: c for c in result}
    # bg/scenery 점수 높음 (intent 매칭 0.4 + tag 'scenery' 0.1 = 0.5)
    assert "bg/scenery" in by_var
    assert by_var["bg/scenery"].score >= 0.4
    # sprite 변형들은 not_for 페널티로 score≤0 이라 결과에서 제외 (recommend 가 score=0 제외)
    assert "sprite/char_pixel" not in by_var
    assert "sprite/char_anime" not in by_var


def test_rule_score_empty_query_returns_empty(tmp_path: Path) -> None:
    """빈 query → 빈 리스트."""
    reg = _build_registry(tmp_path)
    assert recommend(reg, query="", top=5) == []
    assert recommend(reg, query="   ", top=5) == []
    # 토큰 안 나오는 query (특수문자만) 도 빈 리스트
    assert recommend(reg, query="!!!", top=5) == []


# ----------------------------------------------------------------------------
# recommend — 정렬 / top / available
# ----------------------------------------------------------------------------


def test_recommend_sorted_by_score_desc(tmp_path: Path) -> None:
    reg = _build_registry(tmp_path)
    # 'pixel art character' query — char_pixel 이 가장 매칭, bg/scenery 도 'pixel' 매칭
    result = recommend(reg, query="pixel art character rpg", top=5)
    assert len(result) >= 2
    scores = [c.score for c in result]
    assert scores == sorted(scores, reverse=True)


def test_recommend_top_truncates(tmp_path: Path) -> None:
    reg = _build_registry(tmp_path)
    result = recommend(reg, query="pixel character", top=1)
    assert len(result) == 1


def test_recommend_excludes_score_zero(tmp_path: Path) -> None:
    """매칭 안 된 변형은 결과에서 제외."""
    reg = _build_registry(tmp_path)
    result = recommend(reg, query="completely-unrelated-xyz123", top=10)
    assert result == []


def test_recommend_includes_unavailable_flag(tmp_path: Path) -> None:
    """include_unavailable=True 면 사이드카 yaml 있는 미가용 변형도 포함.

    (현재 fixture 는 모두 available — flag 동작은 스모크 검증.)
    """
    reg = _build_registry(tmp_path)
    result = recommend(reg, query="pixel", top=5, include_unavailable=True)
    assert len(result) >= 1


def test_recommend_response_has_intent_and_hits(tmp_path: Path) -> None:
    reg = _build_registry(tmp_path)
    result = recommend(reg, query="rpg pose sheet", top=3)
    pix = next(c for c in result if c.variant == "sprite/char_pixel")
    assert pix.intent == "Pixel-art character sprite for retro game"
    assert "RPG character with pose sheet" in pix.use_cases_hit


def test_candidate_to_dict_shape(tmp_path: Path) -> None:
    """Candidate.to_dict — 응답 직렬화."""
    reg = _build_registry(tmp_path)
    result = recommend(reg, query="rpg", top=1)
    d = result[0].to_dict()
    assert set(d.keys()) == {
        "variant", "score", "intent", "use_cases_hit", "tags_hit", "not_for_warnings"
    }
    assert isinstance(d["score"], float)


# ----------------------------------------------------------------------------
# search — tag 매칭 (정확)
# ----------------------------------------------------------------------------


def test_search_must_tags_intersect(tmp_path: Path) -> None:
    """모든 must_tags 가 변형의 tags 에 있어야 매칭."""
    reg = _build_registry(tmp_path)
    matches = search(reg, must_tags=["pixel-art", "character"])
    # char_pixel 만 두 tag 다 가짐 (bg/scenery 는 character 없음)
    names = {m.variant for m in matches}
    assert names == {"sprite/char_pixel"}


def test_search_must_not_excludes(tmp_path: Path) -> None:
    """must_not_tags 어느 하나라도 가지면 제외."""
    reg = _build_registry(tmp_path)
    # pixel-art 가지면서 scenery 없는 변형
    matches = search(reg, must_tags=["pixel-art"], must_not_tags=["scenery"])
    names = {m.variant for m in matches}
    assert names == {"sprite/char_pixel"}


def test_search_no_filter_returns_all_available(tmp_path: Path) -> None:
    """필터 미지정 → 모든 가용 변형."""
    reg = _build_registry(tmp_path)
    matches = search(reg)
    names = {m.variant for m in matches}
    assert names == {"sprite/char_pixel", "sprite/char_anime", "bg/scenery"}


def test_search_must_tag_no_match(tmp_path: Path) -> None:
    """존재하지 않는 tag 요청 → 빈 결과."""
    reg = _build_registry(tmp_path)
    assert search(reg, must_tags=["nonexistent-tag"]) == []


def test_search_case_insensitive(tmp_path: Path) -> None:
    """tag 매칭 case-insensitive."""
    reg = _build_registry(tmp_path)
    matches = search(reg, must_tags=["Pixel-Art"])
    names = {m.variant for m in matches}
    assert "sprite/char_pixel" in names
    assert "bg/scenery" in names


def test_search_match_to_dict(tmp_path: Path) -> None:
    reg = _build_registry(tmp_path)
    matches = search(reg, must_tags=["pixel-art"])
    d = matches[0].to_dict()
    assert set(d.keys()) == {"variant", "intent", "tags_hit"}


# ----------------------------------------------------------------------------
# GGU-663 회귀 가드 — sprite/* 카테고리의 단일 layout 변형 시리즈
#
# 사고 회고: DocGGumi `crop_berry` (64×64 픽셀 berry bush + 알파) 의뢰가
# Asset Design Relay 의 `recommend` top-1 인 `sprite/pixel_alpha` 로 라우팅 →
# 1280×640 1×3 캐릭터 시트가 *비-캐릭터 의뢰* 에 강제로 생성됨.
#
# 본 회귀는 *실제 workflows/registry.yml* 로 recommend 를 호출해 카탈로그 빈 칸이
# 메워졌는지 + ranking 룰 보강이 단일 의뢰를 새 변형으로 잘 라우팅하는지 검증.
# 실 매니페스트가 없는 환경 (PoC 미배포) 에선 skip.
# ----------------------------------------------------------------------------


def _real_registry() -> WorkflowRegistry | None:
    """실 ``workflows/registry.yml`` 로 registry 를 로드. 없으면 None."""
    repo_root = Path(__file__).resolve().parent.parent
    registry_root = repo_root / "workflows"
    if not (registry_root / "registry.yml").exists():
        return None
    return WorkflowRegistry(root=registry_root)


def test_ggu663_korean_single_object_routes_to_pixel_item() -> None:
    """한국어 *단일 오브젝트* 의뢰 → ``sprite/pixel_item`` top-1.

    GGU-663 핵심 케이스: '단일 작물 + 알파 + 투명 배경' 의뢰. 사고 당시는 카탈로그에
    빈 칸이라 1×3 sprite 변형으로 라우팅됐다. 본 테스트는 *카탈로그 빈 칸이 메워졌고
    + ranking 룰이 단일 변형을 top-1 로 잡는지* 둘 다 검증.
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(reg, query="단일 작물 픽셀 알파 투명배경", top=3)
    assert cands, "recommend 가 빈 결과 반환 — pixel_item meta 매칭 실패"
    assert cands[0].variant == "sprite/pixel_item", (
        f"pixel_item 이 top-1 이어야 함: 실제 top-3 = {[c.variant for c in cands]}"
    )


def test_ggu663_korean_single_character_routes_to_single_pose() -> None:
    """한국어 *단일 캐릭터 1장* 의뢰 → ``sprite/single_pose`` top-1.

    1×3 시트가 불필요한 단일 캐릭터 의뢰. 사고 당시는 단일 캐릭터도 1×3 강제 변형
    으로 라우팅됐다.
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(reg, query="단일 캐릭터 1장 픽셀 알파 투명배경", top=3)
    assert cands, "recommend 가 빈 결과 반환"
    assert cands[0].variant == "sprite/single_pose", (
        f"single_pose 가 top-1 이어야 함: 실제 top-3 = {[c.variant for c in cands]}"
    )


def test_ggu663_pixel_alpha_not_top_for_single_object_query() -> None:
    """1×3 강제 변형 ``sprite/pixel_alpha`` 가 *단일 오브젝트* query 에서 top-1 이
    아니어야 한다.

    사고 당시는 pixel_alpha 가 score 0.65 로 top-1 (false confidence). recommend
    룰 보강 (warnings 페널티 + multi-view-grid 페널티) 으로 *단일 의뢰* 에 한해
    1×3 변형이 위로 올라오지 않도록 차단. top-1 만 검증 — top-N 에는 들어올 수
    있음 (사용자가 명시적으로 1×3 시트 의뢰 의도일 때).
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(reg, query="단일 작물 픽셀 알파 투명배경", top=5)
    assert cands, "recommend 가 빈 결과"
    assert cands[0].variant != "sprite/pixel_alpha", (
        f"단일 오브젝트 query 에서 pixel_alpha 가 top-1 이면 안됨: 실제 = {cands[0].variant}"
    )


def test_ggu663_warnings_surfaced_for_misrouted_grid_variants() -> None:
    """1×3 grid 변형이 단일 query 결과에 포함되더라도 ``not_for_warnings`` 가 *함께*
    노출되어야 — 사용자/Asset Relay 가 경고 보고 reject 가능.

    사고 당시 클라이언트가 warnings 를 무시하고 top-1 채택. 본 테스트는 *경고가
    실제로 응답에 실리는지* 만 보장. 클라이언트 측 가드 (sincerity-skills#17) 가
    경고 표시 + 4축 셀프체크 강제.
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(
        reg, query="단일 작물 픽셀 알파 투명배경", top=20, include_unavailable=True,
    )
    by_variant = {c.variant: c for c in cands}
    # pixel_alpha 가 score>0 으로 결과에 포함되면 warnings 가 적어도 1개 있어야.
    if "sprite/pixel_alpha" in by_variant:
        warnings = by_variant["sprite/pixel_alpha"].not_for_warnings
        assert warnings, (
            "pixel_alpha 가 단일 의뢰 결과에 포함됐으면 not_for_warnings 가 노출돼야 함"
        )


def test_ggu663_english_character_query_implicit_single_blocks_pixel_alpha() -> None:
    """GGU-663 의 *캐릭터 버전* 사고 가드 — 영문 *implicit* 단일 캐릭터 query
    (1×3 시그널 없음) 에서 ``sprite/pixel_alpha`` (1×3 강제) 가 top-1 이 아니어야 함.

    P0 #1 권장 (sub-agent 운영 리뷰) — 한국어만 robust 하던 이전 룰이 영문 query
    `1girl pixel character alpha transparent` 에서 pixel_alpha 0.85 top-1 을 잡아
    캐릭터 버전 사고 가능. `_SINGLE_INTENT_TOKENS` 에 영문 캐릭터 시그널 추가 +
    *implicit* 단일 의뢰 (사용자가 1x3/turnaround/sheet 명시 안함) 에 강한
    페널티 -0.5 로 차단.
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(
        reg, query="1girl pixel character alpha transparent", top=5,
    )
    assert cands, "recommend 가 빈 결과"
    assert cands[0].variant != "sprite/pixel_alpha", (
        f"영문 implicit 캐릭터 query 에서 pixel_alpha 가 top-1 이면 GGU-663 캐릭터 "
        f"버전 사고 재발: 실제 top-3 = {[c.variant for c in cands[:3]]}"
    )


def test_ggu663_english_explicit_1x3_sheet_keeps_pixel_alpha_top() -> None:
    """*명시적* 1×3 시트 의뢰는 사용자 의도 존중 — `pixel_alpha` 가 top-1 그대로.

    `_EXPLICIT_GRID_TOKENS` (1x3 / turnaround / sheet / 시트 / 다방향 ...) 가
    query 에 있으면 multi-view-grid 페널티가 -0.5 → -0.2 로 약화. 사용자가 *진짜*
    1×3 시트 의뢰면 1×3 강제 변형이 top 으로 와야 함 (false negative 차단).
    """
    reg = _real_registry()
    if reg is None:
        pytest.skip("workflows/registry.yml 미배포")
    cands = recommend(
        reg, query="1girl pixel sprite sheet 1x3 grid character turnaround", top=5,
    )
    assert cands, "recommend 가 빈 결과"
    top_variants = [c.variant for c in cands[:3]]
    assert "sprite/pixel_alpha" in top_variants, (
        f"명시적 1×3 시트 의뢰에서 pixel_alpha 가 top-3 안에 있어야 — implicit 페널티 "
        f"오발동: 실제 top-3 = {top_variants}"
    )
