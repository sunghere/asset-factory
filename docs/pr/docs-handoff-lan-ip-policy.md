# HANDOFF.md LAN IP — DHCP 가변성 명시

## 한 줄 요약

`HANDOFF.md` 의 "로컬 머신" 표에 박혀있던 LAN IP (`192.168.50.95`) 제거. DHCP 로
가변임을 명시 + 영구 고정 옵션 (Tailscale / 공유기 예약) 안내.

## 증상

`192.168.50.250` (이전 IP) 으로 접속 시 연결 거부. 진단해보니 DHCP 가 `.95` 로
바꿔놓은 상태. 가이드에 박힌 IP 와 실제 IP 가 어긋나는 사고 — 본 PR 로 소스를
정리.

## 원인

- `HANDOFF.md:36` — `LAN IP | \`192.168.50.95\`` 박힘. DHCP 변경 시 stale.

## 수정

- `HANDOFF.md:36` 박힌 IP 제거 → `DHCP 할당 — 가변. ipconfig getifaddr en0 로 즉시 확인. 영구 고정은 Tailscale 또는 공유기 DHCP 예약`

ComfyUI 서버 (`192.168.50.225`) 등 다른 LAN 머신 IP 는 별 정책이라 그대로.

## 검증

```
grep '192.168.50.\(250\|95\)' HANDOFF.md   → 0 hits
```

## scope 밖 / 후속

- `sunghere/sincerity-skills` PR #22 (`asset-factory-api` SKILL.md / api.md
  base URL localhost 우선) — 본 PR 의 짝.
- 로컬 hermes skill `paperclip-administration` 도 같은 패턴 — 별도 정리 (외부 repo 아님)
- 메모리 (`§Paperclip LAN: 3101→3100. 192.168.50.250/...`) 갱신

## Related

- `sunghere/asset-factory` PR #69 (`49faec0`) — 운영 메인 default `0.0.0.0:47823` binding (본 PR 의 전제)
