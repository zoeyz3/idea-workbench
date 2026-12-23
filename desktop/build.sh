#!/bin/zsh
set -eu
cd "${0:A:h:h}"
out=${BUILD_DIR:-"${TMPDIR:-/tmp}/idea-workbench-build"}
export BUILD_DIR="$out"
mkdir -p "$out/swift-cache" "$out/Workbench.iconset"
if [[ "${1:-}" != "--ui-only" ]]; then
  ./desktop/package-engine.sh
fi
swiftc -module-cache-path "$out/swift-cache" -target arm64-apple-macos13.0 -O desktop/main.swift -o "$out/Workbench"
swiftc -module-cache-path "$out/swift-cache" desktop/icon.swift -o "$out/icon"
"$out/icon" "$out/Workbench.iconset"
[[ "$out/Workbench.icns" -nt desktop/icon.swift ]] || iconutil --convert icns "$out/Workbench.iconset" -o "$out/Workbench.icns"
release=$(mktemp -d "$out/release.XXXXXXXX")
app="$release/灵感工作台.app"
dest="$app/Contents/Resources"
mkdir -p "$dest" "$app/Contents/MacOS"
cp desktop/Info.plist "$app/Contents/"
cp "$out/Workbench" "$app/Contents/MacOS/"
cp "$out/Workbench.icns" "$dest/"
ditto "$out/engine/idea" "$dest/engine"
.venv/bin/python desktop/render.py "$dest/index.html"
codesign --force --sign "${IDEA_CODESIGN_IDENTITY:--}" "$app"
codesign --verify --deep --strict "$app"
echo "$app"
