#!/usr/bin/env bash
# Tries what the update button does on throwaway copies: good and bad downloads, then an app that replaces itself.
# No windows. usage: bash scripts/test_update.sh [debug binary] [a real release zip of 2.0.2]
# UPDATE_TEST_PLACE=/Applications tries it in the Applications folder.
set -euo pipefail
cd "$(dirname "$0")/.."
BIN="${1:-$(swift build --disable-sandbox --show-bin-path)/PokeRoam}"
REAL="${2:-}"
DIR="$(mktemp -d "${UPDATE_TEST_PLACE:-/tmp}/pokeroam-update.XXXXXX")"
PORT=8832
API="http://127.0.0.1:${PORT}/tags"
mkdir -p "${DIR}/www/tags" "${DIR}/home/Library/Application Support/PokeRoam"

# A tiny app that only leaves a note with its version, so that nothing shows up on the screen
cat > "${DIR}/note.c" <<'C'
#include <stdio.h>
int main(void) { FILE *f = fopen(NOTE, "w"); if (f) fclose(f); return 0; }
C
make_app() { # folder, version, bundle id
  local c="${DIR}/$1/PokeRoam.app/Contents"
  mkdir -p "$c/MacOS" "$c/Resources"
  clang -DNOTE="\"${DIR}/opened-$2\"" -o "$c/MacOS/PokeRoam" "${DIR}/note.c"
  echo "{\"version\":\"$2\",\"notes\":\"\"}" > "$c/Resources/version.json"
  cat > "$c/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>CFBundleExecutable</key><string>PokeRoam</string>
<key>CFBundleIdentifier</key><string>$3</string><key>CFBundlePackageType</key><string>APPL</string>
<key>LSUIElement</key><true/></dict></plist>
P
  codesign --force --deep --sign - "${DIR}/$1/PokeRoam.app" 2>/dev/null
}
release() { # version, folder with the app, checksum (empty: the right one), file name, address
  local zip="${DIR}/www/$1.zip" sum="${3:-}"
  ditto -c -k --keepParent "${DIR}/$2/PokeRoam.app" "$zip"
  publish "$1" "${sum:-sha256:$(shasum -a 256 "$zip" | cut -d' ' -f1)}" "${4:-PokeRoam-v$1-macOS-arm64.zip}" "${5:-http://127.0.0.1:${PORT}/$1.zip}"
}
publish() {
  echo "{\"assets\":[{\"name\":\"$3\",\"digest\":\"$2\",\"browser_download_url\":\"$4\"}]}" > "${DIR}/www/tags/v$1"
}
ID=com.pokeroam.app
make_app old 1.0.0 $ID
make_app new 9.9.9 $ID
make_app other 9.9.4 com.example.other
make_app changed 9.9.3 $ID; echo changed >> "${DIR}/changed/PokeRoam.app/Contents/Info.plist"
make_app broken 0.0.0 $ID; rm "${DIR}/broken/PokeRoam.app/Contents/MacOS/PokeRoam"
release 9.9.9 new
release 9.9.1 new "sha256:$(printf '0%.0s' {1..64})"
release 9.9.2 new
release 9.9.3 changed
release 9.9.4 other
release 9.9.5 new "" "PokeRoam-v9.9.5-Windows-x64.exe"
release 9.9.7 new "" "" "http://localhost:${PORT}/9.9.7.zip"
release 9.9.8 new; sed -i '' 's/"digest":"[^"]*"/"digest":null/' "${DIR}/www/tags/v9.9.8"
if [ -n "${REAL}" ]; then
  cp "${REAL}" "${DIR}/www/2.0.2.zip"
  publish 2.0.2 "sha256:$(shasum -a 256 "${REAL}" | cut -d' ' -f1)" PokeRoam-v2.0.2-macOS-arm64.zip "http://127.0.0.1:${PORT}/2.0.2.zip"
fi
(cd "${DIR}/www" && exec python3 -m http.server --bind 127.0.0.1 "${PORT}" >/dev/null 2>&1) & SERVER=$!; disown
trap 'kill ${SERVER} 2>/dev/null; rm -rf "${DIR}"' EXIT
sleep 0.7

ENV=(POKEROAM_DEV=1 CFFIXED_USER_HOME="${DIR}/home" MINIGAME_TEST_PART=update UPDATE_TEST_API="${API}" UPDATE_TEST_DIR="${DIR}")
env "${ENV[@]}" ${REAL:+UPDATE_TEST_REAL=1} "${BIN}" --minigame-test

# The real thing: the app is opened like any other, replaces itself, ends, and the new one opens. Several times, because
# opening an app in the moment after it ended once did nothing although `open` reported success.
# The last two rounds are the automatic update, which waits until the app is not in use.
SAVE="${DIR}/home/Library/Application Support/PokeRoam/state.json"
for round in 1 2 3 4 5 6 7; do
  HOW=button; [ "${round}" -gt 5 ] && HOW=automatic
  rm -f "${SAVE}"
  ARGS=(); for e in "${ENV[@]}" UPDATE_TEST_SELF="${HOW}"; do ARGS+=(--env "$e"); done
  SELF="${DIR}/self${round}/PokeRoam.app"
  make_app "self${round}" 1.0.0 $ID
  cp "${BIN}" "${SELF}/Contents/MacOS/PokeRoam"
  cp -R "$(dirname "${BIN}")/PokeRoam_PokeRoam.bundle" "${SELF}/Contents/Resources/"
  codesign --force --deep --sign - "${SELF}" 2>/dev/null
  rm -f "${DIR}/opened-9.9.9"
  open -g -n "${ARGS[@]}" --stdout "${DIR}/self.log" "${SELF}" --args --minigame-test
  for _ in $(seq 1 50); do [ -e "${DIR}/opened-9.9.9" ] && break; sleep 0.2; done
  if [ ! -e "${DIR}/opened-9.9.9" ] || ! grep -q 9.9.9 "${SELF}/Contents/Resources/version.json"; then
    echo "[FAIL] round ${round} (${HOW}): the app did not replace itself and open again"; cat "${DIR}/self.log"; exit 1
  fi
  if [ "${HOW}" = automatic ] && ! grep -Eq '"autoUpdatedTo" ?: ?"9.9.9"' "${SAVE}"; then
    echo "[FAIL] round ${round}: it is not saved that the app restarted for this version"; exit 1
  fi
done
echo "[PASS] the app replaced itself and opened again, 5 of 5 with the button and 2 of 2 alone"
