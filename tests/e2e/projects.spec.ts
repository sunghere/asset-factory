import { expect, test, request as pwRequest } from '@playwright/test';

/**
 * Critical user flow coverage (design doc §"User Journey Storyboards"):
 *  1. 신규 사용자 첫 batch — picker → "+ New" 모달 → 자동 선택.
 *  2. /projects 진입 → archive → BatchNew picker 에서 사라짐.
 *  3. /projects 의 purge dry-run → confirm → DB row 부재.
 *  4. archive 후 /assets 에서 read 정상 + archived 뱃지.
 *
 * 각 spec 은 unique slug 를 써서 다른 spec 과 충돌하지 않는다 (timestamp 접
 * 미사). dev server 가 같은 DB 를 공유하므로 isolation 은 slug 명으로만.
 *
 * afterAll teardown: e2e-* slug 잔여물을 직접 archive→purge 로 정리 — local
 * dev DB 에 누적되지 않게. 실패 케이스에도 동작하도록 best-effort.
 */

const ts = () => Date.now().toString(36);

test.afterAll(async () => {
  const ctx = await pwRequest.newContext({ baseURL: 'http://127.0.0.1:8000' });
  try {
    const r = await ctx.get('/api/projects?include_archived=true');
    if (!r.ok()) return;
    const { items } = await r.json();
    for (const p of items as Array<{ slug: string; archived_at: string | null }>) {
      if (!p.slug.startsWith('e2e-')) continue;
      try {
        if (!p.archived_at) await ctx.post(`/api/projects/${p.slug}/archive`);
        await ctx.post(`/api/projects/${p.slug}/purge?confirm=true`);
      } catch {
        // best-effort — leftover 가 다음 run 에서도 cleanup.
      }
    }
  } finally {
    await ctx.dispose();
  }
});

test('flow 1 — 신규 사용자 첫 batch (picker → +New 모달 → 자동 선택)', async ({ page }) => {
  const slug = `e2e-flow1-${ts()}`;

  await page.goto('/app/batches/new');
  // picker 옆 + New 버튼.
  await page.getByTestId('picker-new-project').click();

  // 모달 — slug + display_name + Create.
  const slugInput = page.locator('input[placeholder="wooridul-factory"]');
  await expect(slugInput).toBeVisible();
  await slugInput.fill(slug);
  await page.locator('input[placeholder="Wooridul Factory"]').fill(`E2E ${slug}`);
  await page.getByRole('button', { name: 'Create' }).click();

  // 모달 닫히고 picker (Combobox 트리거) 가 새 slug 의 display_name 표시.
  await expect(slugInput).toBeHidden();
  const picker = page.getByTestId('picker-project');
  await expect(picker).toContainText(slug);
});

test('flow 2 — archive 후 BatchNew picker 에서 사라짐', async ({ page }) => {
  const slug = `e2e-flow2-${ts()}`;

  // /projects 진입 → 신규 등록 (이번에는 /projects 의 + New Project).
  await page.goto('/app/projects');
  await page.getByTestId('new-project-btn').click();
  await page.locator('input[placeholder="wooridul-factory"]').fill(slug);
  await page.locator('input[placeholder="Wooridul Factory"]').fill(`E2E ${slug}`);
  await page.getByRole('button', { name: 'Create' }).click();

  // 행이 보임. 'text=<slug>' substring 매처는 페이지 제목 prefix
  // (E2E <slug>) · 정확 행 · 이벤트 로그 (Created <slug>) 셋 모두에
  // 매칭되어 strict mode 에서 깨진다. 행 컨테이너로 좁혀서 확정.
  const row = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();
  await expect(row).toBeVisible();

  // ⋯ → Archive.
  await row.scrollIntoViewIfNeeded();
  await row.getByRole('button', { name: 'actions' }).click();
  await page.getByRole('button', { name: 'Archive' }).click();

  // BatchNew picker (Combobox) 에 더 이상 안 나옴.
  await page.goto('/app/batches/new');
  await page.getByTestId('picker-project').click();
  const opts = page.locator('[role="option"]');
  await expect(opts.filter({ hasText: slug })).toHaveCount(0);
});

test('flow 3 — archive → purge dry-run → confirm → DB 부재', async ({ page, request }) => {
  const slug = `e2e-flow3-${ts()}`;

  // setup: 등록 + archive.
  await page.goto('/app/projects');
  await page.getByTestId('new-project-btn').click();
  await page.locator('input[placeholder="wooridul-factory"]').fill(slug);
  await page.locator('input[placeholder="Wooridul Factory"]').fill(`E2E ${slug}`);
  await page.getByRole('button', { name: 'Create' }).click();

  // 행이 보일 때까지 대기 — slug 가 페이지 곳곳 (제목/이벤트 로그) 에
  // 등장하므로 listitem 컨테이너로 좁혀서 매칭.
  const row = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();
  await row.waitFor();
  await row.getByRole('button', { name: 'actions' }).click();
  await page.getByRole('button', { name: 'Archive' }).click();

  // archived 만 보이게 토글.
  await page.getByLabel('Show archived').check();
  // archived 표시 후에도 같은 컨테이너로 row 재탐색 (re-render 안전).
  const archivedRow = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();
  await archivedRow.waitFor();

  // ⋯ → Purge…
  // 메뉴는 ProjectRow.jsx:418~ 의 position: absolute + z-index: 10 으로
  // 행 아래로 펼쳐진다. 다음 listitem 이 그 자리를 덮어 pointer-events
  // 가로채는 케이스 + onMouseLeave 로 메뉴가 자동 닫히는 케이스 둘 다
  // 회피: (1) row 를 viewport 안으로 끌어와 다음 행에 가리지 않게,
  // (2) Purge 버튼을 archivedRow 컨테이너 내부에서만 찾아 다른 행의
  // 동명 버튼과 분리, (3) 메뉴가 열리고 Purge 가 visible 할 때까지 대기.
  await archivedRow.scrollIntoViewIfNeeded();
  await archivedRow.getByRole('button', { name: 'actions' }).click();
  const purgeBtn = archivedRow.getByRole('button', { name: /Purge/ });
  await expect(purgeBtn).toBeVisible();
  await purgeBtn.click();

  // 모달 — slug 타이핑 후 destructive 버튼 enable.
  const confirmInput = page.locator('input[placeholder="' + slug + '"]');
  await expect(confirmInput).toBeVisible();
  await confirmInput.fill(slug);
  await page.getByRole('button', { name: 'Permanently delete' }).click();

  // backend 가 DB 에서 제거됐는지 — 고정 timeout 대신 polling (subagent #9).
  await expect
    .poll(async () => (await request.get(`/api/projects/${slug}`)).status(), {
      timeout: 5000,
      intervals: [200, 400, 800],
    })
    .toBe(404);
});

test('flow 4 — archive 후 /assets 에서 read 정상', async ({ page }) => {
  const slug = `e2e-flow4-${ts()}`;
  await page.goto('/app/projects');
  await page.getByTestId('new-project-btn').click();
  await page.locator('input[placeholder="wooridul-factory"]').fill(slug);
  await page.locator('input[placeholder="Wooridul Factory"]').fill(`E2E ${slug}`);
  await page.getByRole('button', { name: 'Create' }).click();
  // 같은 안티패턴 회피 — listitem 컨테이너로 좁힘.
  const row = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();
  await row.waitFor();

  await row.getByRole('button', { name: 'actions' }).click();
  await page.getByRole('button', { name: 'Archive' }).click();

  // /assets 사이드바 필터 (Combobox) — archived 옵션이 hint ⊘ 와 함께 노출.
  await page.goto('/app/assets');
  await page.getByTestId('filter-project').click();
  const archivedOption = page.locator('[role="option"]').filter({ hasText: slug });
  await expect(archivedOption).toBeVisible();
  // ⊘ 마크 (archived 표식) 가 옵션에 포함.
  await expect(archivedOption).toContainText('⊘');
});
