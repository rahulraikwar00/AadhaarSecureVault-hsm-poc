#!/usr/bin/env bash
# Start Aadhaar Secure Vault (web + business-api + vault-api) via Docker Compose,
# wait until every service answers, then print the URLs to open.
set -euo pipefail
cd "$(dirname "$0")"

OPEN_BROWSER=0
for arg in "$@"; do
  case "$arg" in
    --open) OPEN_BROWSER=1 ;;
    -h|--help)
      cat <<'EOF'
Usage: ./start.sh [--open]

  --open    Also open the demo page in your default browser.

Starts all services with Docker Compose, waits for health checks to pass,
then prints the project page, demo, and API URLs.
Stop everything later with ./stop.sh
EOF
      exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 1 ;;
  esac
done

# --- colors (only on a real terminal, respect NO_COLOR) ---
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  B=$'\033[1m'; G=$'\033[32m'; R=$'\033[31m'; C=$'\033[36m'; D=$'\033[2m'; N=$'\033[0m'
else
  B=''; G=''; R=''; C=''; D=''; N=''
fi

step() { printf '\n%s==> %s%s\n' "$B$C" "$1" "$N"; }
ok()   { printf '%s  OK%s  %s\n' "$G" "$N" "$1"; }
fail() { printf '%s  FAILED%s  %s\n' "$R" "$N" "$1" >&2; }

echo
echo "${B}==============================================================${N}"
echo "${B}  Aadhaar Secure Vault — starting services${N}"
echo "${B}==============================================================${N}"

# --- prerequisites ---------------------------------------------------------
step "Checking prerequisites"
if ! command -v docker >/dev/null 2>&1; then
  fail "docker not found. Install Docker first: https://docs.docker.com/get-docker/"
  exit 1
fi
ok "docker CLI found ($(docker --version | sed 's/,.*//'))"
if ! docker info >/dev/null 2>&1; then
  fail "Docker daemon is not running. Start Docker Desktop (or 'sudo systemctl start docker'), then re-run ./start.sh"
  exit 1
fi
ok "Docker daemon is running"
if ! docker compose version >/dev/null 2>&1; then
  fail "'docker compose' plugin not found. Install Docker Compose v2: https://docs.docker.com/compose/install/"
  exit 1
fi
ok "docker compose found"

# --- start -----------------------------------------------------------------
step "Starting services: web (:8081) + business-api (:8000) + vault-api (:8001)"
printf '%s  (first run builds images and can take a minute; output below)%s\n' "$D" "$N"
docker compose up -d --build

# --- wait for health -------------------------------------------------------
step "Waiting for services to become healthy"
wait_for() {
  local name="$1" url="$2" tries=45 i=1
  printf '  %-14s %s' "$name" "$url"
  while [ "$i" -le "$tries" ]; do
    if curl -fsS -m 2 -o /dev/null "$url" 2>/dev/null; then
      ok "$name healthy"
      return 0
    fi
    printf '.'
    sleep 2
    i=$((i + 1))
  done
  echo
  fail "$name did not answer at $url within ~90s"
  return 1
}

HEALTHY=1
wait_for "web"          "http://localhost:8081/"        || HEALTHY=0
wait_for "business-api" "http://localhost:8000/health"   || HEALTHY=0
wait_for "vault-api"    "http://localhost:8001/health"   || HEALTHY=0

if [ "$HEALTHY" -ne 1 ]; then
  echo
  fail "One or more services failed to start. Diagnostics:"
  docker compose ps || true
  echo "  Recent logs:  docker compose logs --tail=50"
  echo "  Port busy?    ports 8081 / 8000 / 8001 must be free (another app may already use one)"
  exit 1
fi

# --- report ----------------------------------------------------------------
HSM_MODE="$(curl -fsS -m 3 http://localhost:8001/health 2>/dev/null | sed -n 's/.*"hsm_mode"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
[ -n "$HSM_MODE" ] || HSM_MODE="unknown"

step "Ready — open these in your browser"
cat <<EOF
${B}┌────────────────────────────────────────────────────────────────┐${N}
${B}│${N}  Project page    ${C}http://localhost:8081/${N}
${B}│${N}  ${G}Live demo${N}        ${C}http://localhost:8081/demo.html${N}
${B}│${N}  business-api    ${C}http://localhost:8000/health${N}  ${D}(docs: /docs)${N}
${B}│${N}  vault-api       ${C}http://localhost:8001/health${N}  ${D}(docs: /docs)${N}
${B}│${N}  HSM mode        ${C}${HSM_MODE}${N}
${B}└────────────────────────────────────────────────────────────────┘${N}
EOF

printf '\n%sQuick try:%s\n' "$B" "$N"
cat <<'EOF'
  curl -X POST http://localhost:8000/register \
    -H "Content-Type: application/json" \
    -d '{"aadhaar_number":"123456789012","name":"Jane Example"}'
EOF

step "Containers"
docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null || docker compose ps

printf '\n%sStop everything:%s  ./stop.sh        %sLogs:%s  docker compose logs -f\n' "$B" "$N" "$B" "$N"
printf '%sTip: use the demo page (tab 1) — health indicators there should be green for both APIs.%s\n' "$D" "$N"

# --- optional browser open ---------------------------------------------------
if [ "$OPEN_BROWSER" -ne 1 ] && [ -t 0 ]; then
  printf '\nOpen the live demo in your browser now? [y/N] '
  read -r reply || reply=""
  case "$reply" in [Yy]*) OPEN_BROWSER=1 ;; esac
fi

if [ "$OPEN_BROWSER" -eq 1 ]; then
  URL="http://localhost:8081/demo.html"
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
  elif command -v open >/dev/null 2>&1; then
    open "$URL"
  else
    echo "No browser opener found — open this URL manually: $URL"
  fi
fi

echo
ok "Done. The demo is waiting at http://localhost:8081/demo.html"
