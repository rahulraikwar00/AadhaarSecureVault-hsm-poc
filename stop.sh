#!/usr/bin/env bash
# Stop Aadhaar Secure Vault services started by ./start.sh (docker compose down).
# Usage: ./stop.sh [--volumes]
set -euo pipefail
cd "$(dirname "$0")"

REMOVE_VOLUMES=0
for arg in "$@"; do
  case "$arg" in
    -v|--volumes) REMOVE_VOLUMES=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: ./stop.sh [--volumes]

  --volumes, -v   Also remove Docker volumes (docker compose down -v).

Stops and removes the web, business-api and vault-api containers.
Vault data is held in memory, so it is lost on stop either way.
Start again anytime with ./start.sh
EOF
      exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 1 ;;
  esac
done

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  B=$'\033[1m'; G=$'\033[32m'; C=$'\033[36m'; D=$'\033[2m'; N=$'\033[0m'
else
  B=''; G=''; C=''; D=''; N=''
fi

echo
echo "${B}==============================================================${N}"
echo "${B}  Aadhaar Secure Vault — stopping services${N}"
echo "${B}==============================================================${N}"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker not found — nothing to stop (is Docker installed?)." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "'docker compose' plugin not found — nothing to stop." >&2
  exit 1
fi

RUNNING="$(docker compose ps --services --filter status=running 2>/dev/null | tr '\n' ' ' || true)"
if [ -n "${RUNNING// }" ]; then
  printf '\n%s==> %sStopping:%s %s\n' "$B" "$C" "$N" "$RUNNING"
else
  printf '\n%s==> %sNo running services found for this project (continuing anyway)%s\n' "$B" "$C" "$N"
fi

printf '\n%s==> %sRemoving containers%s' "$B" "$C" "$N"
if [ "$REMOVE_VOLUMES" -eq 1 ]; then
  printf ' %s(including volumes)%s' "$D" "$N"
fi
printf '\n'

if [ "$REMOVE_VOLUMES" -eq 1 ]; then
  docker compose down -v
else
  docker compose down
fi

echo
echo "${B}--------------------------------------------------------------${N}"
printf '%s  OK%s  All services stopped. Ports 8081 / 8000 / 8001 are free.\n' "$G" "$N"
printf '  Start again any time:  %s./start.sh%s\n' "$B" "$N"
echo "${B}--------------------------------------------------------------${N}"
echo
