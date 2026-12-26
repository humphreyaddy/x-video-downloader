#!/bin/sh
# Builds XVD.app and installs it. Usage: ./app/build.sh [install folder, default /Applications]
set -eu
cd "$(dirname "$0")"
dest="${1:-/Applications}/XVD.app"
work=$(mktemp -d)
bundle="$work/XVD.app/Contents"
mkdir -p "$bundle/MacOS" "$bundle/Resources/docs" "$work/XVD.iconset"

swiftc -O main.swift -o "$bundle/MacOS/XVD"
swiftc icon.swift -o "$work/icon" && "$work/icon" "$work/icon.png"
for s in 16 32 128 256 512; do
  sips -z $s $s "$work/icon.png" --out "$work/XVD.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$work/icon.png" --out "$work/XVD.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$work/XVD.iconset" -o "$bundle/Resources/XVD.icns"
cp Info.plist "$bundle/"
cp ../xvd.py "$bundle/Resources/"
cp ../docs/index.html "$bundle/Resources/docs/"
codesign --force --sign - "$work/XVD.app"
ditto "$work/XVD.app" "$dest"
echo "Installed $dest"
