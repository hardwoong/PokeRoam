#!/usr/bin/env bash
# Runs a debug build with its own save folder, so testing never touches the real save or the friend server.
# The Settings tab of a debug build has a panel that forces every desktop event and rarity.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEV_HOME="${ROOT_DIR}/.build/dev-home"
REAL_DATA="${HOME}/Library/Application Support/PokeRoam"
DEV_DATA="${DEV_HOME}/Library/Application Support/PokeRoam"

# The copied save holds the friend device secret, so keep the folder private to this account.
mkdir -p "${DEV_HOME}"
chmod 700 "${DEV_HOME}"

cd "${ROOT_DIR}"
swift build --disable-sandbox

if [ ! -d "${DEV_DATA}" ]; then
  mkdir -p "${DEV_DATA}"
  # Start from copies of the current save and sprite cache; the originals are only read.
  for item in state.json sprites items animated; do
    [ -e "${REAL_DATA}/${item}" ] && cp -R "${REAL_DATA}/${item}" "${DEV_DATA}/"
  done
fi

POKEROAM_DEV=1 CFFIXED_USER_HOME="${DEV_HOME}" "$(swift build --disable-sandbox --show-bin-path)/PokeRoam" "$@"
