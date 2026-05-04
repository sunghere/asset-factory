#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 운영 메인 default — LAN-facing 47823.
# 테스트 / 단발 실험은 명시적으로 AF_HOST=127.0.0.1 AF_PORT=8000 ./run-dev.sh start
# (운영 DB / 큐 와 분리하기 위해 *반드시* 다른 포트 + 별도 ASSET_FACTORY_DATA_DIR
#  사용 권장).
HOST="${AF_HOST:-0.0.0.0}"
PORT="${AF_PORT:-47823}"
CMD="${1:-start}"
RUN_DIR="$ROOT_DIR/.run"
PID_FILE="$RUN_DIR/asset-factory-dev.pid"
META_FILE="$RUN_DIR/asset-factory-dev.meta"
LOG_FILE="$RUN_DIR/asset-factory-dev.log"

is_running() {
  if [[ ! -f "$PID_FILE" ]]; then
    return 1
  fi
  local pid
  pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [[ -z "${pid:-}" ]]; then
    return 1
  fi
  kill -0 "$pid" 2>/dev/null
}

start_server() {
  mkdir -p "$RUN_DIR"
  if is_running; then
    echo "[dev] already running (pid=$(cat "$PID_FILE"))"
    if [[ -f "$META_FILE" ]]; then
      echo "[dev] $(cat "$META_FILE")"
    else
      echo "[dev] app=http://$HOST:$PORT/app/  (meta missing — restart 권장)"
    fi
    return 0
  fi

  local mode_label="운영 메인"
  if [[ "$PORT" != "47823" ]]; then
    mode_label="비-기본 (mode=test 또는 사용자 지정)"
  fi

  echo "[dev] starting Asset Factory (frontend+backend) — mode=$mode_label"
  echo "[dev] host=$HOST port=$PORT"
  echo "[dev] data=${ASSET_FACTORY_DATA_DIR:-$ROOT_DIR/data}"
  echo "[dev] db=${ASSET_FACTORY_DB_PATH:-${ASSET_FACTORY_DATA_DIR:-$ROOT_DIR/data}/asset-factory.db}"
  echo "[dev] app=http://$HOST:$PORT/app/"
  echo "[dev] log=$LOG_FILE"

  # Catalog metadata: external curated yaml from sincerity-skills repo
  # Falls back to bundled config/sd_catalog.yml if external path missing.
  EXTERNAL_CATALOG="$HOME/workspace/sincerity-skills/sd-catalog/sd_catalog.yml"
  if [[ -f "$EXTERNAL_CATALOG" ]]; then
    export SD_CATALOG_PATH="$EXTERNAL_CATALOG"
    echo "[dev] sd_catalog=$SD_CATALOG_PATH (external)"
  fi

  nohup "$ROOT_DIR/.venv/bin/uvicorn" server:app --host "$HOST" --port "$PORT" --reload \
    >"$LOG_FILE" 2>&1 < /dev/null &
  echo $! > "$PID_FILE"
  # status / restart 가 같은 host:port 를 다시 보여줄 수 있도록 meta 캐시
  printf "host=%s port=%s app=http://%s:%s/app/\n" \
    "$HOST" "$PORT" "$HOST" "$PORT" > "$META_FILE"
  echo "[dev] started pid=$(cat "$PID_FILE")"
}

stop_server() {
  if ! is_running; then
    rm -f "$PID_FILE" "$META_FILE"
    echo "[dev] not running"
    return 0
  fi
  local pid
  pid="$(cat "$PID_FILE")"
  echo "[dev] stopping pid=$pid"
  kill "$pid" 2>/dev/null || true
  sleep 0.5
  if kill -0 "$pid" 2>/dev/null; then
    echo "[dev] force killing pid=$pid"
    kill -9 "$pid" 2>/dev/null || true
  fi
  rm -f "$PID_FILE" "$META_FILE"
  echo "[dev] stopped"
}

status_server() {
  if is_running; then
    echo "[dev] running pid=$(cat "$PID_FILE")"
    if [[ -f "$META_FILE" ]]; then
      # meta 캐시가 시작 시점의 host:port 를 보존 — env var 휘발성 회피
      cat "$META_FILE" | sed 's/^/[dev] /'
    else
      echo "[dev] app=http://$HOST:$PORT/app/  (meta missing — env 추정값)"
    fi
    echo "[dev] log=$LOG_FILE"
  else
    echo "[dev] stopped"
  fi
}

case "$CMD" in
  start)
    start_server
    ;;
  stop)
    stop_server
    ;;
  restart)
    stop_server
    start_server
    ;;
  status)
    status_server
    ;;
  *)
    echo "Usage: ./run-dev.sh [start|stop|restart|status]"
    exit 1
    ;;
esac
