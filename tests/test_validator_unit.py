"""validator.py 단위 테스트."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from validator import (
    AnchorLockResult,
    _count_colors,
    check_anchor_center_consistency,
    validate_anchor_lock,
    validate_asset,
)


def test_validate_asset_passes_png_with_alpha(tmp_path: Path) -> None:
    path = tmp_path / "ok.png"
    Image.new("RGBA", (4, 4), (255, 0, 0, 128)).save(path, format="PNG")

    result = validate_asset(path, expected_size=4, max_colors=4)

    assert result.passed is True
    assert result.has_alpha is True
    assert result.color_count == 1
    assert result.message == "검증 통과"


def test_validate_asset_reports_size_palette_and_format_failures(tmp_path: Path) -> None:
    path = tmp_path / "bad.jpg"
    image = Image.new("RGB", (4, 4))
    for x in range(4):
        for y in range(4):
            image.putpixel((x, y), (x * 40, y * 40, (x + y) * 20))
    image.save(path, format="JPEG")

    result = validate_asset(path, expected_size=8, max_colors=2)

    assert result.passed is False
    assert result.has_alpha is False
    assert "크기 불일치" in result.message
    assert "팔레트 초과" in result.message
    assert "포맷 오류" in result.message


def test_validate_asset_skips_palette_check_when_max_colors_none(tmp_path: Path) -> None:
    """max_colors=None 이면 팔레트 초과 여부 무관하게 검증 통과."""
    path = tmp_path / "rich.png"
    img = Image.new("RGB", (4, 4))
    for x in range(4):
        for y in range(4):
            img.putpixel((x, y), (x * 64, y * 64, (x + y) * 32))
    img.save(path, format="PNG")

    result = validate_asset(path, expected_size=None, max_colors=None)

    assert result.passed is True
    assert "팔레트" not in result.message


class _MockImageWithExhaustedPalette:
    def convert(self, _mode: str) -> _MockImageWithExhaustedPalette:
        return self

    def getcolors(self, *, maxcolors: int) -> None:
        assert maxcolors == 1024 * 1024
        return None


def test_count_colors_caps_when_palette_exceeds_limit() -> None:
    assert _count_colors(_MockImageWithExhaustedPalette()) == 1024 * 1024


def test_validate_asset_require_alpha_fails_when_no_alpha(tmp_path: Path) -> None:
    """require_alpha=True 이고 알파 채널이 없으면 fail."""
    path = tmp_path / "no_alpha.png"
    Image.new("RGB", (4, 4), (255, 0, 0)).save(path, format="PNG")

    result = validate_asset(path, require_alpha=True)

    assert result.passed is False
    assert result.has_alpha is False
    assert "알파 채널 누락" in result.message


def test_validate_asset_require_alpha_passes_when_has_alpha(tmp_path: Path) -> None:
    """require_alpha=True 이고 알파 채널이 있으면 pass."""
    path = tmp_path / "with_alpha.png"
    Image.new("RGBA", (4, 4), (255, 0, 0, 128)).save(path, format="PNG")

    result = validate_asset(path, max_colors=None, require_alpha=True)

    assert result.passed is True
    assert result.has_alpha is True
    assert "알파 채널 누락" not in result.message


def test_validate_asset_require_alpha_false_ignores_missing_alpha(tmp_path: Path) -> None:
    """require_alpha=False (기본값) 이면 알파 없어도 통과."""
    path = tmp_path / "no_alpha.png"
    Image.new("RGB", (4, 4), (0, 0, 0)).save(path, format="PNG")

    result = validate_asset(path, max_colors=None, require_alpha=False)

    assert result.passed is True
    assert "알파" not in result.message


# ──────────────────────────────────────────────────────────────
# validate_anchor_lock — anchor lock 단위 테스트 (GGU-759)
# ──────────────────────────────────────────────────────────────


def _make_anchor_image(
    tmp_path: Path,
    name: str,
    canvas: int = 256,
    subject_w: int = 100,
    subject_h: int = 180,
    center_x: int = 128,
    bottom_y: int = 240,
    alpha_mode: bool = True,
) -> Path:
    """anchor lock 테스트용 256×256 RGBA PNG 생성 헬퍼.

    center_x / bottom_y 기준으로 불투명 subject 사각형을 배치한다.
    """
    path = tmp_path / name
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    left = center_x - subject_w // 2
    top = bottom_y - subject_h
    right = left + subject_w
    bottom = top + subject_h
    # 범위 클램프
    left = max(0, left)
    top = max(0, top)
    right = min(canvas, right)
    bottom = min(canvas, bottom)
    for x in range(left, right):
        for y in range(top, bottom):
            img.putpixel((x, y), (200, 100, 50, 255))
    if not alpha_mode:
        img = img.convert("RGB")
    img.save(path, format="PNG")
    return path


def test_anchor_lock_passes_for_valid_image(tmp_path: Path) -> None:
    """정상 anchor lock 이미지 — 통과."""
    path = _make_anchor_image(
        tmp_path, "ok.png",
        subject_w=100, subject_h=180,
        center_x=128, bottom_y=240,
    )
    result = validate_anchor_lock(path)
    assert result.passed is True, result.message
    assert result.center_x is not None
    assert result.bbox_bottom == 240
    assert result.max_side is not None
    assert result.max_side <= 224


def test_anchor_lock_fails_on_wrong_canvas_size(tmp_path: Path) -> None:
    """캔버스 크기 불일치 → 실패."""
    path = tmp_path / "big.png"
    img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    img.putpixel((256, 256), (255, 0, 0, 255))
    img.save(path, format="PNG")

    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "캔버스 크기 불일치" in result.message


def test_anchor_lock_fails_when_no_alpha_channel(tmp_path: Path) -> None:
    """alpha 채널 없는 이미지 → 실패."""
    path = _make_anchor_image(tmp_path, "rgb.png", alpha_mode=False)
    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "알파 채널 없음" in result.message
    assert result.bbox is None


def test_anchor_lock_fails_when_subject_too_large(tmp_path: Path) -> None:
    """subject bbox 긴 변 > 224px → 실패."""
    path = _make_anchor_image(
        tmp_path, "big_subject.png",
        subject_w=230, subject_h=100,
        center_x=128, bottom_y=200,
    )
    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "subject 크기 초과" in result.message


def test_anchor_lock_fails_when_off_center(tmp_path: Path) -> None:
    """subject 가 수평 중앙에서 많이 벗어난 경우 → 실패."""
    path = _make_anchor_image(
        tmp_path, "off_center.png",
        subject_w=80, subject_h=150,
        center_x=50,  # 많이 왼쪽
        bottom_y=240,
    )
    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "수평 중앙 벗어남" in result.message


def test_anchor_lock_fails_when_bottom_not_at_240(tmp_path: Path) -> None:
    """발끝이 y=240 에서 많이 벗어난 경우 → 실패."""
    path = _make_anchor_image(
        tmp_path, "high_bottom.png",
        subject_w=80, subject_h=150,
        center_x=128,
        bottom_y=100,  # y=240 과 많이 차이남
    )
    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "발끝 위치 벗어남" in result.message


def test_anchor_lock_fails_on_empty_image(tmp_path: Path) -> None:
    """완전 투명 이미지 (비투명 픽셀 없음) → 실패."""
    path = tmp_path / "empty.png"
    Image.new("RGBA", (256, 256), (0, 0, 0, 0)).save(path, format="PNG")

    result = validate_anchor_lock(path)
    assert result.passed is False
    assert "비투명 픽셀 없음" in result.message
    assert result.bbox is None


# ──────────────────────────────────────────────────────────────
# check_anchor_center_consistency — 5-sample 일관성 검사 (GGU-759)
# ──────────────────────────────────────────────────────────────


def test_anchor_consistency_passes_when_centers_close(tmp_path: Path) -> None:
    """5개 이미지의 bbox center_x 편차 ≤ 4px → 통과."""
    paths = [
        _make_anchor_image(
            tmp_path, f"sample_{i}.png",
            subject_w=80, subject_h=150,
            center_x=128 + i,  # 128, 129, 130, 131, 132 → 편차 4px
            bottom_y=240,
        )
        for i in range(5)
    ]
    passed, msg = check_anchor_center_consistency(paths, max_deviation=4)
    assert passed is True, msg


def test_anchor_consistency_fails_when_centers_spread(tmp_path: Path) -> None:
    """bbox center_x 편차 > 4px → 실패."""
    paths = [
        _make_anchor_image(
            tmp_path, f"spread_{i}.png",
            subject_w=80, subject_h=150,
            center_x=110 + i * 10,  # 110, 120, 130, 140, 150 → 편차 40px
            bottom_y=240,
        )
        for i in range(5)
    ]
    passed, msg = check_anchor_center_consistency(paths, max_deviation=4)
    assert passed is False
    assert "편차" in msg


def test_anchor_consistency_empty_list_fails() -> None:
    """빈 리스트 → 실패."""
    passed, msg = check_anchor_center_consistency([])
    assert passed is False
