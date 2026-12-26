#!/bin/sh
# Put Nuqta in your applications menu. No administrator rights needed.
set -e
here=$(cd "$(dirname "$0")" && pwd)
target="${XDG_DATA_HOME:-$HOME/.local/share}/nuqta-app"
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

if [ "$here" != "$target" ]; then
  rm -rf "$target"
  mkdir -p "$target" "$menu"
  cp -R "$here/." "$target/"
fi
cat > "$menu/nuqta.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=Nuqta
Comment=Clean, chart and analyse data
Exec="$target/Nuqta"
Icon=$target/nuqta.png
Categories=Office;Science;
Terminal=false
ENTRY
echo "Nuqta is now in your applications menu."
