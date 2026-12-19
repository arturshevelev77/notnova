#!/bin/sh
# NotNova Browser — установка в домашний каталог пользователя (без root).
#   ./install.sh            -> ~/.local/opt/notnova + ярлык в меню приложений
#   NOTNOVA_DEST=/opt/notnova ./install.sh
set -eu

SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="${NOTNOVA_DEST:-$HOME/.local/opt/notnova}"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"

if [ -d "$DEST" ] && [ "$SRC" != "$DEST" ]; then
  rm -rf "$DEST"
fi

if [ "$SRC" != "$DEST" ]; then
  mkdir -p "$(dirname "$DEST")"
  cp -a "$SRC" "$DEST"
fi
chmod +x "$DEST/notnova-bin"

mkdir -p "$APPS"
for s in 16 32 48 64 128 256 512; do
  src="$DEST/integration/icons/notnova-$s.png"
  if [ -f "$src" ]; then
    mkdir -p "$ICONS/${s}x${s}/apps"
    cp -f "$src" "$ICONS/${s}x${s}/apps/notnova.png"
  fi
done
mkdir -p "$ICONS/scalable/apps"
cp -f "$DEST/integration/icons/notnova.svg" "$ICONS/scalable/apps/notnova.svg" 2>/dev/null || true

sed "s|@INSTALL_DIR@|$DEST|g" "$DEST/integration/notnova.desktop.in" > "$APPS/notnova.desktop"
chmod 644 "$APPS/notnova.desktop"

update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
kbuildsycoca6 >/dev/null 2>&1 || true

echo "NotNova установлен в: $DEST"
echo "Запуск: $DEST/notnova-bin  (или «NotNova Browser» в меню приложений)"
