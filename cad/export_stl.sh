#!/bin/bash
# Export every printable part of five_more_minutes_car.scad to cad/stl/ (one STL per part).
#   bash cad/export_stl.sh            all parts
#   bash cad/export_stl.sh test base  only these
set -e
cd "$(dirname "$0")"
SCAD=five_more_minutes_car.scad
OS=""
# 1) the copy that is running right now (works even when opened straight from the DMG)
PID=$(pgrep -x OpenSCAD | head -1)
if [ -n "$PID" ]; then
  RUN=$(ps -o comm= -p "$PID")
  [ -x "$RUN" ] && OS="$RUN"
fi
# 2) wherever it is installed: Spotlight by bundle id, then common locations
APPS=$(mdfind "kMDItemCFBundleIdentifier == 'org.openscad.OpenSCAD'" 2>/dev/null)
while [ -z "$OS" ] && IFS= read -r app; do
  [ -n "$app" ] && [ -x "$app/Contents/MacOS/OpenSCAD" ] && { OS="$app/Contents/MacOS/OpenSCAD"; break; }
done <<< "$APPS"
if [ -z "$OS" ]; then
  for c in /Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD "$HOME"/Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD \
           /Volumes/*/OpenSCAD*.app/Contents/MacOS/OpenSCAD "$HOME"/Downloads/OpenSCAD*.app/Contents/MacOS/OpenSCAD \
           "$(command -v openscad || true)"; do
    if [ -x "$c" ]; then OS="$c"; break; fi
  done
fi
if [ -z "$OS" ]; then echo "OpenSCAD not found: open OpenSCAD first, then run this again"; exit 1; fi
echo "OpenSCAD: $OS"
mkdir -p stl
PARTS=("$@")
[ ${#PARTS[@]} -eq 0 ] && PARTS=(test base shell stand)
for p in "${PARTS[@]}"; do
  echo "→ $p"
  "$OS" -o "stl/fmm_${p}.stl" -D "part=\"$p\"" "$SCAD" 2>&1 | grep -E "WARNING|ERROR|Total rendering|Volumes" || true
  ls -lh "stl/fmm_${p}.stl" | awk '{print "   " $5 "  " $9}'
done
echo "done: $(pwd)/stl"
