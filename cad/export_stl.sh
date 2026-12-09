#!/bin/bash
# Export every printable part of five_more_minutes_car.scad to cad/stl/ (one STL per part).
#   bash cad/export_stl.sh            all parts
#   bash cad/export_stl.sh test base  only these
set -e
cd "$(dirname "$0")"
SCAD=five_more_minutes_car.scad
OS=""
# wherever it is installed: Spotlight by bundle id, then common locations
APPS=$(mdfind "kMDItemCFBundleIdentifier == 'org.openscad.OpenSCAD'" 2>/dev/null)
while IFS= read -r app; do
  [ -n "$app" ] && [ -x "$app/Contents/MacOS/OpenSCAD" ] && { OS="$app/Contents/MacOS/OpenSCAD"; break; }
done <<< "$APPS"
if [ -z "$OS" ]; then
  for c in /Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD "$HOME"/Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD \
           "$(command -v openscad || true)"; do
    if [ -x "$c" ]; then OS="$c"; break; fi
  done
fi
if [ -z "$OS" ]; then echo "OpenSCAD not found (looked up org.openscad.OpenSCAD with Spotlight)"; exit 1; fi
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
