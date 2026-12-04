#!/bin/sh
# 봄날 메모 설치: 메뉴 아이콘 + 로그인할 때 자동 시작. sudo 필요 없음.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS" "$HOME/.config/autostart"
cat > "$APPS/bommemo.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=봄날 메모
Comment=스티커 메모 (폰과 동기화)
Exec=python3 "$DIR/bommemo.py"
Icon=$DIR/bommemo.png
Categories=Utility;
Terminal=false
DESK
cp "$APPS/bommemo.desktop" "$HOME/.config/autostart/bommemo.desktop"
echo "설치 끝: 메뉴에서 '봄날 메모'로 찾을 수 있고, 다음 로그인부터 자동으로 켜집니다."
