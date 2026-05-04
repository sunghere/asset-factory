# fix(projects): row menu 를 portal 로 — stacking context 자기-가림 해결

## 증상

- main 브랜치 Playwright e2e job 이 빨간 상태 유지 (PR #58 머지 이래).
- `tests/e2e/projects.spec.ts` flow 2/3 가 두 종류 실패:
  1. (v1 fix 전) `expect(page.locator('text=' + slug)).toBeVisible()` 가
     strict mode violation — slug 가 페이지 곳곳 (제목/행/이벤트 로그) 에
     매칭.
  2. (v1 fix 후, 본 PR 의 진짜 root cause) flow 3 의 Purge 버튼 클릭이
     `TimeoutError: locator.click 8000ms exceeded` —
     `<div role="listitem" class="project-row archived"> intercepts
     pointer events`. Purge 버튼은 `visible/enabled/stable` 상태인데도.

## 원인 — UI 구조 버그

`ProjectRow` (Projects.jsx:319) 의 `.project-row` 가 `position: relative`
로 stacking context 를 만들고, 그 안의 menu 가 `position: absolute;
top: 100%; z-index: 10` 으로 행 아래로 펼쳐진다. 같은 stacking context
안에서 row 의 다른 자식 (상대 위치만 있고 z-index 없음) 이 menu 와
hit-test 에서 경쟁 → row 자체가 자기 menu 의 pointer event 를 가로채는
케이스 발생. 사용자가 마우스로 빠르게 클릭할 때는 잘 안 나타나지만
Playwright 의 결정적 stable check 에서 100% 재현.

추가로 `onMouseLeave={() => setMenuOpen(false)}` 가 있어 menu 가 자동
으로 닫히는 race 도 잠재.

## 수정

### `static/app/js/screens/Projects.jsx` — root cause fix

- **menu 를 `ReactDOM.createPortal(..., document.body)` 로 분리.**
  row 의 stacking context 밖으로 빠지므로 다른 row 와 hit-test 경쟁 0.
- **위치 계산 동적**: actions 버튼의 `getBoundingClientRect()` 로 viewport
  좌표 측정 → menu 를 `position: fixed` 로 띄움. resize/scroll 에서 재계산.
- **viewport 우측 8px 마진** 으로 화면 밖으로 안 나감.
- **`zIndex: 1000`**: 모달이 아닌 다른 layer 위에는 정확히 떠야.
- **`onMouseLeave` 자동 닫힘 제거** + **document mousedown / Escape 로
  outside click 처리** — 키보드 접근성도 개선.
- **`aria-haspopup="menu"` + `aria-expanded`** 추가 — 스크린리더 호환.

### `tests/e2e/projects.spec.ts` — 안티패턴 정정 (PR #65 v1 분)

- flow 2/3/4 의 `page.locator('text=' + slug)` 안티패턴 4건을
  `div[role="listitem"].filter({hasText: slug}).first()` 로 교체.
  같은 파일 내 안전 패턴 (line 96 등) 통일.
- flow 3 의 archived 토글 후 `archivedRow` 재탐색 (re-render 안전).
- flow 3 의 Purge 버튼은 `archivedRow` 컨테이너 내부에서 검색
  (page 전역 → row 범위) + scroll/visible 대기.
  → 이 변경 자체로는 v2 에서 timeout 났음 (UI 가 root cause 였기 때문).
  portal fix 와 함께 들어가야 PASS.

## 검증

- 로컬 재현 skip: 본 worktree 에 `node_modules` 미설치 + dev server 가
  8000 점유 중. fix 가 deterministic 한 React 패턴 + 셀렉터 변경이라
  CI 의 Playwright 검증으로 충분.
- v1 (test 만 수정) → strict mode 해결, flow 3 timeout 잔존.
- v2 (test 의 archivedRow scope 좁힘) → 동일 timeout — UI root cause 확정.
- v3 (본 PR 최종, UI portal + test) → CI 결과 확인 예정.

## scope 밖 / 후속

- 다른 화면 (`BatchNew`, `Manual` 등) 의 dropdown menu 도 같은 패턴
  쓰는지 audit 필요 — 별도 PR.
- 본 portal 패턴을 공통 `<DropdownMenu>` 컴포넌트로 추출 가능 — 별도 chore PR.
- AGENTS.md §부록 A 의 사고 회고 템플릿에 본 케이스 추가는 머지 후 1줄.

Refs: #64 (cherry_pick_url 필드 — 본 PR 직전 작업의 e2e flake 노이즈).
