#!/bin/bash
# Menu cubugu uygulamasini derler ve DJ Mode.app olusturur.
set -e
cd "$(dirname "$0")/../djmode/app"
swiftc -swift-version 5 -O main.swift -o DJMode
rm -rf DJMode.app
mkdir -p DJMode.app/Contents/MacOS
cp DJMode DJMode.app/Contents/MacOS/
cat > DJMode.app/Contents/Info.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>DJ Mode</string>
<key>CFBundleDisplayName</key><string>DJ Mode</string>
<key>CFBundleIdentifier</key><string>local.djmode</string>
<key>CFBundleExecutable</key><string>DJMode</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSUIElement</key><true/>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --deep -s - DJMode.app 2>/dev/null || true
echo "hazir: djmode/app/DJMode.app"
echo "kur: cp -R djmode/app/DJMode.app ~/Applications/"
echo "sunucu yolu ayari: defaults write local.djmode djRoot \"$(cd ../.. && pwd)\""
