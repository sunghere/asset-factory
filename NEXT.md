# NEXT — 세션 핸드오프

> Transient 문서. 작성/삭제 규칙은 [`CLAUDE.md`](./CLAUDE.md#세션-핸드오프-nextmd) 참조.

_작성: 2026-05-04 · 세션 종료 시점_

---

## 최근작업

### Projects 화면 재디자인 + 검색 가능 프로젝트 픽커 + 진행중 deep-link

`main` 위 9 files modified, **uncommitted**. `static/app/` 프론트엔드만, 백엔드/
스키마 무변경.

**1. Projects 화면 재디자인** — `static/app/js/screens/Projects.jsx`,
`static/app/css/app.css`

- `StatCell` 신규 + `ProjectRow` 재작성:
  - 좌측 3px **status rail**: active = `--border-strong`, has-active-task =
    `--accent-pick` + `pulseDot`, archived = transparent, purging =
    `--accent-warning` + `purgeShimmer`.
  - 위계 역전: `display_name` 17/600 최상단 · `slug` mono 12 보조줄 · description
    같은 줄 ellipsis (max 380px).
  - 3-stat cell (assets / batches / candid.) — 0 일 때 `—`, ≥1000 은 `1.2k`
    압축. `--bg-elev-2` 카드 + mono 14/600.
  - has-active-task → `pulse-dot + "N running"`. `⋯` 메뉴 dim `opacity:0.55`,
    open/hover 시 1.
- 헤더 한 줄 압축 + 하단 1px hairline (title · counter · Show archived ·
  `+ New Project`). CTA `bg:--bg-elev-3` 한 단계 raise.
- `app.css` 끝: `@keyframes pulseDot`, `@keyframes purgeShimmer`,
  `.project-row` 호버 transition, `prefers-reduced-motion` 대응.

**2. 검색 가능 `Combobox` 신규** — `static/app/js/hooks.jsx` `window.Combobox`

- 시그니처: `options=[{value,label,hint?,disabled?}]`, `value`, `onChange`,
  `multi`, `searchable`, `allLabel` (multi 전용 "전체" pseudo-option, 클릭 시
  `[]`), `clearLabel` (single 전용 empty `''` 매핑), `placeholder`,
  `searchPlaceholder`, `width`, `disabled`, `testId`.
- 키보드: ↑↓/Enter/Esc, 클릭아웃 닫기, `scrollIntoView` 하이라이트.
  `--bg-input/elev-2/border-strong` 기존 토큰만 사용.
- 4 화면 적용:
  - `screens/Assets.jsx` 사이드바 multi — 체크박스 리스트 → Combobox +
    선택 chip × 행. Status/Validation/Category 는 bounded enum 이라 변환 안 함.
    `testId="filter-project"`.
  - `screens/BatchNew.jsx`, `screens/Manual.jsx` 1단계 target single —
    native `<select>` → Combobox. `+ New` 버튼·`picker-new-project` testId
    보존. `testId="picker-project"`.
  - `screens/Export.jsx` single — `clearLabel="— 전체 프로젝트 —"`.

**3. 진행중 deep-link**

- `screens/Projects.jsx` `N running` chip → `<window.Link to="/batches?project=
  <slug>&status=processing">` (점선 underline + ↗ 아이콘 + title 툴팁).
- `screens/Batches.jsx`: `_readBatchesQS()` 신규 (URLSearchParams),
  `projectFilter`/`statusFilter` `useState` 초기값으로 픽업. URL pin 된
  project 가 select option 에 항상 보이도록 `projects` useMemo 에
  `set.add(projectFilter)` 보정.

**4. e2e** (`tests/e2e/projects.spec.ts`)

- flow1: `select.input` + `toHaveValue(slug)` →
  `getByTestId('picker-project')` + `toContainText(slug)`.
- flow2: `select option` 개수 검사 → 픽커 클릭 → `[role="option"]` 개수 검사.
- flow4: `label.row` → 픽커 클릭 → `[role="option"]`. `⊘` 마크 검증은 그대로
  (옵션 `hint` 로 렌더).

**검증** — 코드 brace 균형 + e2e 셀렉터 정합만 정적 확인. 실제 브라우저 검증
미수행 (사용자 dogfood 단계).

---

## 핸드오프

- **미커밋 상태** — `main` 위에 9 파일 modified. feature branch 분리 + PR /
  main 직접 커밋 결정 필요. (이번 변경 자체는 백엔드 무변경, FE 시각/UX.)
- **브라우저 검증** — `/app/projects`, `/app/assets`, `/app/batches/new`,
  `/app/manual`, `/app/export` 각 픽커의 검색·다중·archived hint·click-
  through (`N running` → `/batches` deep-link) 동작 확인 필요. 회귀 발견 시
  fix.
