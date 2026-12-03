#!/usr/bin/env bash
#
# RoomMind – TEST deploy (untracked; lives in handoff/, operates on repo root)
#
# Identical to deploy.sh EXCEPT step 2 purges the remote integration directory
# before untarring. Required whenever the deployed build deletes/renames files
# (e.g. the 2.0.4 purge) or the remote dir may have foreign files (HACS
# mishaps). Overlay-only deploys risk a mixed-version tree whose failure mode
# is a cryptic import/KeyError at boot — see TOU-PORT-PLAN §13 incident.
#
# Usage:  handoff/deploy-test.sh [HA_IP] [SSH_PORT]     (same args as deploy.sh)
#
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [[ -f "${ROOT}/.env" ]]; then
  # shellcheck source=/dev/null
  source "${ROOT}/.env"
fi

HA_IP="${1:-${HA_IP:-localhost}}"
SSH_PORT="${2:-${SSH_PORT:-22}}"
SSH_USER="${SSH_USER:-root}"
REMOTE_CONFIG="${REMOTE_CONFIG:-/config}"

export COPYFILE_DISABLE=1
SSH_OPTS="-p ${SSH_PORT} -o StrictHostKeyChecking=no"
[[ -n "${SSH_KEY:-}" ]] && SSH_OPTS="-i ${SSH_KEY} ${SSH_OPTS}"
SSH_CMD="ssh ${SSH_OPTS}"

echo "==> TEST-deploying RoomMind (purge + exact tree) to ${SSH_USER}@${HA_IP}:${SSH_PORT}"

if [[ -n "$(git -C "${ROOT}" status --porcelain)" ]]; then
  echo "!! working tree dirty — deploy from a clean branch checkout instead"; exit 1
fi
echo "--- Building frontend ---"
(cd "${ROOT}/frontend" && npm run build --silent)
echo "    OK"

echo "--- Purging remote integration dir ---"
${SSH_CMD} "${SSH_USER}@${HA_IP}" \
  "sudo rm -rf ${REMOTE_CONFIG}/custom_components/roommind && sudo mkdir -p ${REMOTE_CONFIG}/custom_components/roommind"

echo "--- Deploying integration (exact tree) ---"
tar czf - -C "${ROOT}/custom_components/roommind" . | \
  ${SSH_CMD} "${SSH_USER}@${HA_IP}" "sudo tar xzf - -C ${REMOTE_CONFIG}/custom_components/roommind/"
echo "    OK"

echo ""
echo "==> Done. Full HA restart recommended for pre-release testing (manifest/WS changes)."
echo "    Rollback: ../roommind-legacy/deploy.sh or HACS redownload of the previous release."
