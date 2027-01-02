#!/bin/sh
# Builds dist/Flicks.app, the Mac app. With --install, also puts it in /Applications (the old copy goes to the Trash).
set -eu
cd "$(dirname "$0")/.."
PATH="$HOME/.blood/bin:$PATH"

app=dist/Flicks.app
version=$(sed -n 's/^version = "\(.*\)"$/\1/p' ../Cargo.toml | head -1)
rm -rf dist
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" dist/icon.iconset
blood build desktop -o "$app/Contents/MacOS/Flicks" --release
for size in 16 32 128 256 512; do
    sips -z $size $size ../assets/brand/app-icon.png --out "dist/icon.iconset/icon_${size}x$size.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) ../assets/brand/app-icon.png --out "dist/icon.iconset/icon_${size}x$size@2x.png" >/dev/null
done
iconutil -c icns dist/icon.iconset -o "$app/Contents/Resources/icon.icns"
rm -r dist/icon.iconset
cp ../THIRD_PARTY_NOTICES "$app/Contents/Resources/"
ditto ../licenses "$app/Contents/Resources/licenses"

cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleExecutable</key><string>Flicks</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundleIdentifier</key><string>local.flicks</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>Flicks</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.entertainment</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSLocalNetworkUsageDescription</key><string>To reach a Flicks server in your home.</string>
</dict>
</plist>
PLIST
plutil -lint -s "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
echo "built blood/$app"

if [ "${1:-}" = "--install" ]; then
    dest=/Applications/Flicks.app
    # Copied beside it first, so that a full disk leaves the old one where it is.
    rm -rf "$dest.new"
    ditto "$app" "$dest.new" || { rm -rf "$dest.new"; exit 1; }
    if [ -e "$dest" ]; then mv "$dest" "$HOME/.Trash/Flicks $(date +%Y%m%d-%H%M%S).app"; fi
    mv "$dest.new" "$dest"
    echo "installed $dest"
fi
