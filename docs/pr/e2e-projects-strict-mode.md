# fix(e2e): projects.spec.ts strict mode locator 위반 4건 정정

## 증상

`tests/e2e/projects.spec.ts` 의 flow 2/3 (그리고 잠재적으로 4) 가
strict mode violation 으로 실패. CI 의 Playwright e2e job 이 main 에서
빨간 상태로 유지 중.

```
Error: strict mode violation: locator('text=e2e-flow2-XXX')
  resolved to 3 elements:
    1) <span>E2E e2e-flow2-XXX</span>     // 페이지 제목 prefix
    2) <span>e2e-flow2-XXX</span>         // 정확 행
    3) <span>Created e2e-flow2-XXX</span> // 이벤트 로그
  > 70 | await expect(page.locator('text=' + slug)).toBeVisible();
```

## 원인

PR #58 (Projects 재디자인) 머지 후 `/app/projects` 화면이 같은 slug 를
**여러 위치에 노출**:

1. 페이지 제목 영역에 `display_name` (`E2E <slug>`) 으로 prefix 매칭.
2. listitem 행 안에 정확한 slug.
3. 활동 로그/타임라인에 `Created <slug>` 형태로 prefix 매칭.

기존 spec 의 `page.locator('text=' + slug)` 는 substring 매처라 셋
모두에 매칭 → Playwright strict mode 가 거부. flow 1 은 picker
modal 이 별도 layer 라 영향 없었고, flow 2/3 가 깨졌고 flow 4 도
같은 안티패턴이라 잠재 회귀.

## 수정

flow 2/3/4 의 4개 호출 지점에서 `'text=' + slug` 안티패턴을 같은
파일의 안전한 패턴 (line 74, 96 의 listitem 컨테이너 필터) 으로 교체:

```ts
// 변경 전 — 페이지 곳곳의 slug 텍스트에 매칭, strict mode 위반.
await expect(page.locator('text=' + slug)).toBeVisible();
await page.locator(`text=${slug}`).first().scrollIntoViewIfNeeded();
const row = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();

// 변경 후 — listitem 컨테이너로 좁혀 행 자체만 확정.
const row = page.locator('div[role="listitem"]').filter({ hasText: slug }).first();
await expect(row).toBeVisible();
await row.scrollIntoViewIfNeeded();
```

flow 3 의 archived 토글 후 분기는 row reference 가 stale 할 수 있어
`archivedRow` 로 재탐색 (이미 있던 패턴) 을 명시적으로 활용.

## 검증

- `git diff --stat` — 1 파일, +15 -9. spec 만 수정, 프로덕션 코드 변경 0.
- 로컬 재현은 skip (dev server 가 8000 점유 중 + worktree 에 node_modules 미설치).
  fix 가 deterministic 한 셀렉터 변경이라 CI 에서 검증 충분.
- 안티패턴 잔재 확인:
  ```
  grep -nE "text='\+ slug|text=' \+ slug|text=\$\{slug\}" tests/e2e/projects.spec.ts
  ✓ no anti-pattern remaining
  ```

## scope 밖 / 후속

- flow 1 의 picker modal 흐름은 영향 없음 (동일 패턴 미사용).
- 다른 e2e spec 파일 (`projects-validation.spec.ts` 등) 에 같은 안티패턴
  있는지는 본 PR scope 밖 — 별도 audit PR.
- AGENTS.md §2 의 known-flake 섹션에 "Playwright projects.spec strict
  mode" 회고 추가는 본 PR 머지 후 다음 documentation pass 에서 (1줄).
