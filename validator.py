"""Validator module for Asset Factory - 에셋 기술 검증."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image


@dataclass(slots=True)
class ValidationResult:
    """에셋 검증 결과."""

    width: int
    height: int
    image_format: str
    color_count: int
    has_alpha: bool
    passed: bool
    message: str


@dataclass(slots=True)
class AnchorLockResult:
    """256×256 anchor lock 검증 결과 (GGU-758/GGU-759).

    Anchor lock 규격:
    - 캔버스: 256×256
    - subject bbox 긴 변 ≤ max_subject_side (기본 224px)
    - 수평 중앙: bbox center_x ≈ expected_center_x (기본 128, ±center_tolerance)
    - 수직 하단(발끝): bbox bottom y ≈ expected_bottom_y (기본 240, ±bottom_tolerance)
    """

    passed: bool
    message: str
    bbox: tuple[int, int, int, int] | None  # (left, top, right, bottom)
    center_x: float | None
    bbox_bottom: int | None
    max_side: int | None


def _count_colors(image: Image.Image) -> int:
    """이미지 색상 수를 계산한다."""
    converted = image.convert("RGBA")
    # getcolors(maxcolors=0)은 지원되지 않아 충분히 큰 상한을 사용한다.
    palette = converted.getcolors(maxcolors=1024 * 1024)
    if palette is None:
        return 1024 * 1024
    return len(palette)


def validate_asset(
    image_path: Path,
    expected_size: int | None = None,
    max_colors: int | None = 32,
    require_alpha: bool = False,
) -> ValidationResult:
    """이미지를 메타데이터 기반으로 검증한다."""
    with Image.open(image_path) as image:
        width, height = image.size
        image_format = image.format or "UNKNOWN"
        has_alpha = "A" in image.mode or image.mode in {"LA", "PA"}
        color_count = _count_colors(image)

    messages: list[str] = []
    passed = True

    if expected_size is not None and (width != expected_size or height != expected_size):
        passed = False
        messages.append(f"크기 불일치: {width}x{height} (기대값 {expected_size}x{expected_size})")
    if max_colors is not None and color_count > max_colors:
        passed = False
        messages.append(f"팔레트 초과: {color_count}색 (최대 {max_colors}색)")
    if require_alpha and not has_alpha:
        passed = False
        messages.append("알파 채널 누락")
    if image_format.upper() != "PNG":
        passed = False
        messages.append(f"포맷 오류: {image_format} (PNG 필요)")

    if not messages:
        messages.append("검증 통과")

    return ValidationResult(
        width=width,
        height=height,
        image_format=image_format,
        color_count=color_count,
        has_alpha=has_alpha,
        passed=passed,
        message="; ".join(messages),
    )


def validate_anchor_lock(
    image_path: Path,
    canvas_size: int = 256,
    max_subject_side: int = 224,
    expected_center_x: int = 128,
    expected_bottom_y: int = 240,
    center_tolerance: int = 4,
    bottom_tolerance: int = 8,
) -> AnchorLockResult:
    """256×256 anchor lock 규칙 검증 (GGU-758 명세).

    - 캔버스 크기: canvas_size × canvas_size (기본 256)
    - subject bbox 긴 변 ≤ max_subject_side (기본 224px)
    - 수평 중앙: bbox center_x ≈ expected_center_x (기본 128, ±center_tolerance)
    - 수직 하단(발끝): bbox bottom y ≈ expected_bottom_y (기본 240, ±bottom_tolerance)
    - alpha 채널 필수 (premultiplied alpha 아닌 straight alpha PNG)
    """
    with Image.open(image_path) as image:
        width, height = image.size
        mode = image.mode

        messages: list[str] = []
        passed = True

        if width != canvas_size or height != canvas_size:
            passed = False
            messages.append(
                f"캔버스 크기 불일치: {width}x{height} (기대값 {canvas_size}x{canvas_size})"
            )

        has_alpha = "A" in mode or mode in {"LA", "PA"}
        if not has_alpha:
            passed = False
            messages.append("알파 채널 없음 (anchor lock 는 straight alpha PNG 필수)")
            return AnchorLockResult(
                passed=passed,
                message="; ".join(messages),
                bbox=None,
                center_x=None,
                bbox_bottom=None,
                max_side=None,
            )

        rgba = image.convert("RGBA")
        alpha_ch = rgba.split()[3]
        raw_bbox = alpha_ch.getbbox()

        if raw_bbox is None:
            passed = False
            messages.append("비투명 픽셀 없음 (빈 이미지)")
            return AnchorLockResult(
                passed=passed,
                message="; ".join(messages),
                bbox=None,
                center_x=None,
                bbox_bottom=None,
                max_side=None,
            )

        left, top, right, bottom = raw_bbox
        bbox_w = right - left
        bbox_h = bottom - top
        max_side = max(bbox_w, bbox_h)
        center_x = (left + right) / 2.0

        if max_side > max_subject_side:
            passed = False
            messages.append(
                f"subject 크기 초과: bbox 긴 변 {max_side}px (최대 {max_subject_side}px)"
            )

        cx_diff = abs(center_x - expected_center_x)
        if cx_diff > center_tolerance:
            passed = False
            messages.append(
                f"수평 중앙 벗어남: center_x={center_x:.1f} "
                f"(기대 {expected_center_x}±{center_tolerance})"
            )

        bottom_diff = abs(bottom - expected_bottom_y)
        if bottom_diff > bottom_tolerance:
            passed = False
            messages.append(
                f"발끝 위치 벗어남: bbox_bottom={bottom} "
                f"(기대 {expected_bottom_y}±{bottom_tolerance})"
            )

        if not messages:
            messages.append("anchor lock 통과")

        return AnchorLockResult(
            passed=passed,
            message="; ".join(messages),
            bbox=(left, top, right, bottom),
            center_x=center_x,
            bbox_bottom=bottom,
            max_side=max_side,
        )


def check_anchor_center_consistency(
    image_paths: list[Path],
    max_deviation: int = 4,
) -> tuple[bool, str]:
    """여러 이미지간 anchor lock bbox center 일관성 검사 (GGU-758/GGU-759).

    5종 sample의 bbox center_x가 동일 (최대 편차 ≤ max_deviation)인지 확인.
    image_paths 에 포함된 이미지 모두에 대해 bbox center_x 를 수집하고
    max - min 이 max_deviation 이하인지 검사한다.
    """
    if not image_paths:
        return False, "이미지 경로 없음"

    centers: list[float] = []
    for p in image_paths:
        result = validate_anchor_lock(p)
        if result.center_x is None:
            return False, f"bbox center 계산 불가: {p.name} — {result.message}"
        centers.append(result.center_x)

    deviation = max(centers) - min(centers)
    if deviation > max_deviation:
        return False, (
            f"bbox center 불일관: 편차 {deviation:.1f}px > {max_deviation}px "
            f"(samples: {[round(c, 1) for c in centers]})"
        )

    return True, (
        f"bbox center 일관성 통과: 편차 {deviation:.1f}px ≤ {max_deviation}px"
    )
