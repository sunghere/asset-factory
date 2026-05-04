import { expect, test } from '@playwright/test';

/**
 * Workflow catalog UI 회귀 가드 — `feat/sprite-single-variants` (PR #57) 머지 후
 * 추가. 카탈로그 데이터 driven 노출이라 frontend 코드 변경은 없지만, 신규 변형
 * (sprite/pixel_item, sprite/single_pose) 이 *실제 사용자 화면* 에 등장하는지
 * 보장.
 *
 * Mock 전략 — `/api/comfyui/catalog` 응답을 page.route() 로 fake → ComfyUI 의존
 * 제거 (CI 호환). 다른 endpoint (projects, sd/catalog/usage) 는 real backend.
 *
 * 시나리오:
 *  1. `/app/catalog` 워크플로우 섹션에 sprite/pixel_item + sprite/single_pose
 *     카드가 등장
 *  2. `/app/manual` 의 workflow_category=sprite 선택 시 workflow_variant select
 *     의 option 에 pixel_item + single_pose 노출
 *  3. URL prefill (`?workflow_category=sprite&workflow_variant=single_pose`) 시
 *     해당 변형이 자동 선택됨
 */

const FAKE_CATALOG = {
  fetched_at: '2026-05-04T16:00:00Z',
  stale: false,
  // family 값은 backend `lib/comfyui_catalog._infer_family()` 의 emit 과 정합 —
  // 'pony' (이름 contains 'pony') / 'sdxl' (contains 'xl') / 'unknown' (그 외).
  // hyphoria_v002 는 두 패턴 모두 미매칭 → 'unknown'. pixelArtDiffusionXL 은 'sdxl'.
  // (Copilot review #3180263856 — 임의 값 'illustrious' 가 backend 에서 절대 emit
  // 안 되는 drift 였음.)
  checkpoints: [
    { id: 'hyphoria_v002.safetensors', name: 'hyphoria_v002.safetensors', family: 'unknown', used_by_workflows: ['sprite:single_pose'] },
    { id: 'pixelArtDiffusionXL_spriteShaper.safetensors', name: 'pixelArtDiffusionXL_spriteShaper.safetensors', family: 'sdxl', used_by_workflows: ['sprite:pixel_item'] },
  ],
  loras: [
    { id: 'pixel_art_a3.safetensors', name: 'pixel_art_a3.safetensors', used_by_workflows: ['sprite:pixel_item'] },
    { id: 'pixel_character_sprite_illustrious.safetensors', name: 'pixel_character_sprite_illustrious.safetensors', used_by_workflows: ['sprite:single_pose'] },
  ],
  vaes: [],
  controlnets: [
    { id: 'control-lora-openposeXL2-rank256.safetensors', name: 'control-lora-openposeXL2-rank256.safetensors', used_by_workflows: ['sprite:single_pose'] },
  ],
  upscalers: [],
  workflows: [
    { id: 'sprite:pixel_alpha', category: 'sprite', label: '픽셀 그리드 + 투명배경 (게임 엔진용) ⭐', variants: 1, uses_models: ['hyphoria_v002.safetensors'], uses_loras: ['pixel_character_sprite_illustrious.safetensors'] },
    { id: 'sprite:pixel_item',  category: 'sprite', label: '단일 픽셀 오브젝트 + 알파 (작물·아이템·소품·식물 — 캐릭터 X)', variants: 1, uses_models: ['pixelArtDiffusionXL_spriteShaper.safetensors'], uses_loras: ['pixel_art_a3.safetensors'] },
    { id: 'sprite:single_pose', category: 'sprite', label: '캐릭터 1장 + 알파 (1×3 시트 불필요한 단일 캐릭터)', variants: 1, uses_models: ['hyphoria_v002.safetensors'], uses_loras: ['pixel_character_sprite_illustrious.safetensors'] },
    { id: 'illustration:hyphoria_hires', category: 'illustration', label: 'Hyphoria HiRes', variants: 1, uses_models: ['hyphoria_v002.safetensors'], uses_loras: [] },
  ],
};

test.describe('workflow catalog — sprite/* 신규 단일 layout 변형 노출', () => {
  test.beforeEach(async ({ page }) => {
    // ComfyUI catalog mock — fetched_at/stale/workflows 만 있으면 BatchNew/
    // Manual/Catalog 셋 다 동작.
    await page.route('**/api/comfyui/catalog', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(FAKE_CATALOG),
      });
    });
    // health 도 mock — hooks.jsx 의 전역 오프라인 배너 hook 이 모든 페이지에서
    // 호출 (Dashboard.jsx 도 사용). real backend 의 응답 shape 와 정합 필수 —
    // server.py:1457 `comfyui_health()` 의 success payload (Copilot review
    // #3180263889 — 이전 mock 의 {ok, available, latency_ms} 는 실 endpoint 가
    // 절대 emit 안 하는 임의 키였음).
    await page.route('**/api/comfyui/health', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          host: 'http://127.0.0.1:8188',
          fetched_at: '2026-05-04T16:00:00+00:00',
          comfyui_version: '0.19.3',
          python_version: '3.11.15',
          device_count: 1,
          device_names: ['cuda:0 NVIDIA GeForce RTX 4080 SUPER'],
          queue: { running: 0, pending: 0 },
          workflows_available: 14,
        }),
      });
    });
  });

  test('flow 1 — /app/catalog 워크플로우 섹션에 sprite/pixel_item + sprite/single_pose 카드', async ({ page }) => {
    await page.goto('/app/catalog');

    // 워크플로우 섹션 (h2 또는 h3 에 "워크플로우" 텍스트). Catalog.jsx 의 첫
    // 섹션 (key='workflows', label='워크플로우').
    const workflowsHeader = page.getByRole('heading', { name: /워크플로우/ }).first();
    await expect(workflowsHeader).toBeVisible({ timeout: 10000 });

    // CatalogCard 가 workflow row 의 경우 label 을 primaryName + 별도 label 줄
    // 두 군데 렌더 (Catalog.jsx:271/275) → strict mode 위반 회피 위해
    // *카드 컨테이너* (.catalog-card) 단위로 hasText filter + 정확히 1개 카드
    // 보임으로 검증. 1개 카드 안에 같은 텍스트가 2번 있어도 toHaveCount(1) 은
    // *카드 갯수* 만 셈.
    const cards = page.locator('.catalog-card');
    await expect(
      cards.filter({ hasText: '단일 픽셀 오브젝트 + 알파' }),
    ).toHaveCount(1);
    await expect(
      cards.filter({ hasText: '캐릭터 1장 + 알파' }),
    ).toHaveCount(1);
    // 기존 변형도 여전히 노출 (회귀 가드).
    await expect(
      cards.filter({ hasText: '픽셀 그리드 + 투명배경' }),
    ).toHaveCount(1);
  });

  test('flow 2 — /app/manual 에서 workflow_category=sprite 선택 시 variant select 에 pixel_item + single_pose 옵션', async ({ page }) => {
    await page.goto('/app/manual');

    // 카탈로그 로딩 완료 대기 — workflow_category select 가 등장.
    const categorySelect = page.locator('label', { hasText: 'workflow_category' }).locator('select');
    await expect(categorySelect).toBeVisible({ timeout: 10000 });

    // sprite 카테고리가 옵션에 있는지 + 선택.
    await expect(categorySelect.locator('option', { hasText: 'sprite' })).toHaveCount(1);
    await categorySelect.selectOption('sprite');

    // workflow_variant select 의 option 에 pixel_item + single_pose 노출.
    const variantSelect = page.locator('label', { hasText: 'workflow_variant' }).locator('select');
    await expect(variantSelect).toBeVisible();
    await expect(variantSelect.locator('option', { hasText: 'pixel_item' })).toHaveCount(1);
    await expect(variantSelect.locator('option', { hasText: 'single_pose' })).toHaveCount(1);
    // 기존 pixel_alpha 도 여전히 옵션 — 회귀 가드.
    await expect(variantSelect.locator('option', { hasText: 'pixel_alpha' })).toHaveCount(1);
  });

  test('flow 3 — URL prefill 로 single_pose 자동 선택 (Catalog 워크플로우 카드 click-through)', async ({ page }) => {
    await page.goto('/app/manual?workflow_category=sprite&workflow_variant=single_pose');

    // 카테고리 select 가 sprite 로 prefill.
    const categorySelect = page.locator('label', { hasText: 'workflow_category' }).locator('select');
    await expect(categorySelect).toBeVisible({ timeout: 10000 });
    await expect(categorySelect).toHaveValue('sprite');

    // workflow_variant select 가 single_pose 로 prefill.
    const variantSelect = page.locator('label', { hasText: 'workflow_variant' }).locator('select');
    await expect(variantSelect).toHaveValue('single_pose');
  });
});
