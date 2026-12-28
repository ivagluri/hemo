#!/bin/sh
# Builds build/Hemo.app. macOS needs a real app, with an identifier, for dictation and the like.
set -eu
cd "$(dirname "$0")"
blood build app.main -o build/hemo-app
app=build/Hemo.app
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp app/icon/hemo.icns "$app/Contents/Resources/hemo.icns"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.hemo</string>
<key>CFBundleName</key><string>Hemo</string>
<key>CFBundleExecutable</key><string>Hemo</string>
<key>CFBundleIconFile</key><string>hemo</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.1</string>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>LSEnvironment</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
</dict></plist>
PLIST
# A new file, because macOS caches the signature of one it has already run.
rm -f "$app/Contents/MacOS/Hemo"
mv build/hemo-app "$app/Contents/MacOS/Hemo"
codesign --force --sign - "$app"
echo "ok: $app"
