#!/bin/bash
set -eu
cd "$(dirname "$0")"
app="ARollPanel.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources" work
swiftc -O -target arm64-apple-macos14.0 Sound.swift -o work/ARollSound
swiftc -O -target arm64-apple-macos14.0 Vision.swift -o work/ARollVision
cp Info.plist "$app/"
cp board.html "$app/Resources/"
swiftc -O -target arm64-apple-macos14.0 Panel.swift Board.swift -o "$app/MacOS/ARollPanel"
codesign --force --sign - ARollPanel.app
