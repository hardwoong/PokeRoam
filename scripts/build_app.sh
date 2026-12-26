#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="PokeRoam"
APP_BUNDLE="${ROOT_DIR}/${APP_NAME}.app"

cd "${ROOT_DIR}"
echo "Building ${APP_NAME} (release)..."
MOD_CACHE="/tmp/pokeroam-modcache"
mkdir -p "${MOD_CACHE}"
CLANG_MODULE_CACHE_PATH="${MOD_CACHE}" SWIFTPM_MODULECACHE_OVERRIDE="${MOD_CACHE}" TMPDIR="/tmp" \
  swift build -c release --disable-sandbox -Xswiftc -module-cache-path -Xswiftc "${MOD_CACHE}"

BIN_DIR="$(CLANG_MODULE_CACHE_PATH="${MOD_CACHE}" SWIFTPM_MODULECACHE_OVERRIDE="${MOD_CACHE}" TMPDIR="/tmp" \
  swift build -c release --disable-sandbox --show-bin-path)"
EXECUTABLE="${BIN_DIR}/${APP_NAME}"
RESOURCE_BUNDLE="${BIN_DIR}/${APP_NAME}_${APP_NAME}.bundle"

rm -rf "${APP_BUNDLE}"
mkdir -p "${APP_BUNDLE}/Contents/MacOS"
mkdir -p "${APP_BUNDLE}/Contents/Resources"

cp "${EXECUTABLE}" "${APP_BUNDLE}/Contents/MacOS/${APP_NAME}"
strip -S "${APP_BUNDLE}/Contents/MacOS/${APP_NAME}"  # Debug symbols hold the paths of the computer it was built on
cp "${ROOT_DIR}/Sources/PokeRoam/Resources/pokemon_catalog.json" "${APP_BUNDLE}/Contents/Resources/pokemon_catalog.json"
cp "${ROOT_DIR}/Sources/PokeRoam/Resources/gimmighoul_coin.png" "${APP_BUNDLE}/Contents/Resources/gimmighoul_coin.png"
cp "${ROOT_DIR}/Sources/PokeRoam/Resources/version.json" "${APP_BUNDLE}/Contents/Resources/version.json"
if [ -d "${RESOURCE_BUNDLE}" ]; then
  cp -R "${RESOURCE_BUNDLE}" "${APP_BUNDLE}/Contents/Resources/"
fi

cat > "${APP_BUNDLE}/Contents/Info.plist" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>ko</string>
    <key>CFBundleExecutable</key>
    <string>PokeRoam</string>
    <key>CFBundleIdentifier</key>
    <string>com.pokeroam.app</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>PokeRoam</string>
    <key>CFBundleDisplayName</key>
    <string>PokeRoam</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundleVersion</key>
    <string>1</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>LSMinimumSystemVersion</key>
    <string>14.0</string>
    <key>LSUIElement</key>
    <true/>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
EOF

python3 "${ROOT_DIR}/scripts/make_icon.py" || true
codesign --force --deep --sign - "${APP_BUNDLE}" 2>/dev/null || true
echo "Built standalone app bundle at: ${APP_BUNDLE}"
