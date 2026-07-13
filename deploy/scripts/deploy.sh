#!/usr/bin/env bash
# Deploy (or redeploy) the IPO Digest stack. Idempotent — safe to re-run.
# Pulls latest git, pulls/builds images, restarts what changed, then waits
# for every container's healthcheck and prints a pass/fail summary.
#
# Usage: ./deploy.sh  (as the deploy user, from anywhere)
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
COMPOSE_DIR=$(cd "$SCRIPT_DIR/.." && pwd)
REPO_DIR=$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || true)
HEALTH_TIMEOUT=${HEALTH_TIMEOUT:-300}

cd "$COMPOSE_DIR"

if [[ ! -f .env ]]; then
    echo "ERROR: $COMPOSE_DIR/.env not found — copy .env.example and fill it in first." >&2
    exit 1
fi
if [[ -f docker-compose.override.yml ]]; then
    echo "WARNING: docker-compose.override.yml present — it exposes the scraper" >&2
    echo "         port publicly. Remove it on a production server." >&2
fi

echo "==> Updating repo"
if [[ -n "$REPO_DIR" ]] && git -C "$REPO_DIR" rev-parse --abbrev-ref --symbolic-full-name '@{u}' &>/dev/null; then
    git -C "$REPO_DIR" pull --ff-only
else
    echo "    not a git checkout with an upstream — skipping pull (code was copied here directly)"
fi

echo "==> Pulling pinned images"
docker compose pull --ignore-buildable

echo "==> Building + starting services"
docker compose up -d --build --remove-orphans

echo "==> Waiting for healthchecks (timeout ${HEALTH_TIMEOUT}s)"
deadline=$(( $(date +%s) + HEALTH_TIMEOUT ))
while :; do
    all_healthy=true
    summary=""
    for cid in $(docker compose ps -q); do
        name=$(docker inspect -f '{{.Name}}' "$cid" | sed 's|^/||')
        state=$(docker inspect -f '{{.State.Status}}' "$cid")
        health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid")
        if [[ "$state" == "running" && ( "$health" == "healthy" || "$health" == "none" ) ]]; then
            summary+="  PASS  $name ($state/$health)"$'\n'
        else
            summary+="  ....  $name ($state/$health)"$'\n'
            all_healthy=false
        fi
    done
    if $all_healthy; then
        break
    fi
    if (( $(date +%s) >= deadline )); then
        echo
        echo "DEPLOY FAILED — not all services became healthy in ${HEALTH_TIMEOUT}s:"
        echo "$summary" | sed 's/PASS/pass/; s/\.\.\.\./FAIL/'
        echo "Inspect with: docker compose ps && docker compose logs <service>"
        exit 1
    fi
    sleep 5
done

echo
echo "DEPLOY OK — all services healthy:"
echo "$summary"
docker compose ps
