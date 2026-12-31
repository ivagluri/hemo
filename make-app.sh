#!/bin/sh
# Builds build/Hemo.app, or the program build/Hemo on Linux. macOS needs a real app, with an identifier, for dictation and the like.
# usage: make-app.sh [NAME [PLUGIN_FOLDER...]]   Hemo with everything in plugins/, or build/NAME with just the plugins named.
set -eu
cd "$(dirname "$0")"
name=${1:-Hemo}
if [ $# = 0 ]; then
    for p in plugins/*/package.blood; do
        # Other packages there, such as ones that plugins share, are no plugins.
        if grep -qs "^impl hook.Plugin for Plugin" "$(dirname "$p")"/*.blood; then set -- "$@" "$(dirname "$p")"; fi
    done
else shift; fi
if [ "$(uname)" = Linux ]; then
    mkdir -p build
    # The icon, with round corners, for a menu entry.
    if command -v ffmpeg >/dev/null && [ app/icon/hemo.png -nt build/hemo.png ]; then
        ffmpeg -v error -y -i app/icon/hemo.png -vf "crop=iw*0.86:ih*0.86,scale=1024:1024,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip(230.5-hypot(max(abs(X-511.5)-281.5,0),max(abs(Y-511.5)-281.5,0)),0,1)',scale=256:256" build/hemo.png
    fi
    exec ./with-plugins.sh "build/$name" "$@"
fi
./with-plugins.sh "build/$name-program" "$@"
app=build/$name.app
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
# The icon is made from hemo.png when that has changed.
if [ ! -e build/hemo.icns ] || [ app/icon/hemo.png -nt build/hemo.icns ] || [ app/icon/make-icon.m -nt build/hemo.icns ]; then
    clang -fobjc-arc -framework AppKit app/icon/make-icon.m -o build/make-icon
    build/make-icon app/icon/hemo.png build/hemo.iconset
    iconutil -c icns build/hemo.iconset -o build/hemo.icns
fi
cp build/hemo.icns "$app/Contents/Resources/hemo.icns"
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
</dict></plist>
PLIST
# A new file, because macOS caches the signature of one it has already run.
rm -f "$app/Contents/MacOS/Hemo"
mv "build/$name-program" "$app/Contents/MacOS/Hemo"
codesign --force --sign - "$app"
echo "ok: $app"
