#!/bin/sh
# Собирает NotNova AppImage из уже собранного Linux-архива.
#   make-appimage.sh <версия> <каталог_dist> <путь_к_appimagetool>
set -eu
VERSION="$1"
DIST="$2"
APPIMAGETOOL="$3"
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WORK="$(mktemp -d)"
APPDIR="$WORK/NotNova.AppDir"

mkdir -p "$APPDIR/usr/lib"
tar -xJf "$DIST/NotNova-$VERSION-linux-x86_64.tar.xz" -C "$APPDIR/usr/lib"
mv "$APPDIR/usr/lib/notnova" "$APPDIR/usr/lib/notnova-app"

cat > "$APPDIR/AppRun" << 'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/notnova-app/notnova-bin" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

cp "$ROOT/branding/png/notnova-256.png" "$APPDIR/notnova.png"
cp "$APPDIR/notnova.png" "$APPDIR/.DirIcon"
cat > "$APPDIR/notnova.desktop" << 'DESKTOP'
[Desktop Entry]
Type=Application
Name=NotNova
Comment=NotNova Browser — форк Zen Browser
Exec=AppRun %u
Icon=notnova
Categories=Network;WebBrowser;
Terminal=false
DESKTOP

ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "$DIST/NotNova-$VERSION-x86_64.AppImage"
rm -rf "$WORK"
echo "AppImage: $DIST/NotNova-$VERSION-x86_64.AppImage"
