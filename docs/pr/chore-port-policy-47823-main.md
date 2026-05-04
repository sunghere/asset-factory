# run-dev.sh default 47823 (운영 메인) + status meta 캐시 + AGENTS.md §9

## 한 줄 요약

`run-dev.sh` default 를 운영 메인 (`0.0.0.0:47823`) 으로 변경 + `status` 가
시작 시점의 host:port 를 보존해 보여주는 meta 캐시 도입 + `AGENTS.md` §9 의
"본 서버 (포트 8000)" 표를 운영 47823 / 테스트 8000 분리로 갱신.

직전 sincerity-skills PR #21 (af CLI default 47823) 의 asset-factory 본체 측 짝.

## 증상

1. 멍멍이 LAN-facing 운영 서버를 `0.0.0.0:47823` 로 따로 띄워두고 외부 접근.
   환경변수 없이 `./run-dev.sh start` 하면 default 가 `127.0.0.1:8000` 이라
   별도 인스턴스. 운영 / 테스트가 코드 default 자체로 분리되어있지 않음.
2. `./run-dev.sh status` 가 환경변수 없이 호출되면 default (8000) 만 표시 —
   실제로 `AF_PORT=47823 ./run-dev.sh start` 로 띄운 서버라도 `status` 는
   `app=http://127.0.0.1:8000/app/` 로 거짓 정보 표시. "내가 어떤 포트로 띄웠더라"
   혼동의 일상화.
3. `AGENTS.md` §9 가 "본 서버 (포트 8000)" 으로 적혀있어, 새 에이전트가 본
   문서 따라 8000 으로 호출하던 것.

## 원인

- `run-dev.sh:5-6` — `AF_HOST` default `127.0.0.1`, `AF_PORT` default `8000`
- `run-dev.sh:status_server()` — 시작 시점의 PORT 를 보존하지 않고 *현재
  쉘 env 의 PORT* 를 표시. env 휘발성으로 거짓 정보.
- `AGENTS.md:225` — "포트 8000" 박혀있음.

## 수정

### `run-dev.sh`

- `HOST` default `127.0.0.1` → `0.0.0.0`
- `PORT` default `8000` → `47823`
- `META_FILE` (`.run/asset-factory-dev.meta`) 신규 — `start` 시 그 시점의
  `host=… port=… app=…` 를 텍스트로 저장. `stop` / `restart` 에서 같이 정리.
- `start_server()` — mode label 표시 (`운영 메인` vs `비-기본`), meta 작성
- `status_server()` — meta 가 있으면 그것을 출력, 없으면 env 추정값 + 안내
- `stop_server()` — `META_FILE` 도 같이 삭제

### `AGENTS.md` §9

- "본 서버 (포트 8000)" 1행 → "운영 메인 (47823)" + "테스트 / 단발 실험
  (`AF_HOST=… AF_PORT=8000 …`)" 2행으로 분리
- 사고 회고 한 단락 추가 — 본 PR 의 짝 (sincerity-skills PR #21) 링크

## 검증

```
bash -n run-dev.sh                                                   → syntax OK
ruff check .                                                         → All checks passed!
pytest --ignore=tests/test_generator_comfyui.py -q                   → 517 passed
```

런타임 동작은 멍멍이 직접 운영 서버 재시작 시 검증 (현재 운영 인스턴스
PID 89354 가 `AF_HOST=0.0.0.0 AF_PORT=47823` 명시 override 로 띄워진 상태라
default 변경의 영향 없음).

## scope 밖 / 후속

- 운영 서버 재시작 — 본 PR 머지 후 `./run-dev.sh restart` 만으로 default
  47823 로 복귀 (env 변수 없이도 동일 동작 확보).
- 로컬 hermes skill `~/.hermes/skills/devops/asset-factory-admin/SKILL.md`
  의 `127.0.0.1:8000` 안내도 47823 로 갱신 — 본 repo 가 아닌 로컬 skill 이라
  본 PR 에 포함 X. 본 PR 머지 직후 같은 세션에서 처리.

## Related

- `sunghere/sincerity-skills` PR #21 (`d836ed7`, 머지) — `af` CLI default
  `AF_HOST` 47823. 본 PR 과 짝 (호출자 / 호스트 양쪽 정합).
