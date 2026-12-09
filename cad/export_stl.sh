#!/bin/bash
# Export every printable part of five_more_minutes_car.scad to cad/stl/ (one STL per part).
#   bash cad/export_stl.sh            all parts
#   bash cad/export_stl.sh test base  only these
set -e
cd "$(dirname "$0")"
SCAD=five_more_minutes_car.scad
OS=""
for c in "/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD" \
         /Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD "$(command -v openscad || true)"; do
  if [ -x "$c" ]; then OS="$c"; break; fi
done
if [ -z "$OS" ]; then echo "OpenSCAD not found in /Applications"; exit 1; fi
mkdir -p stl
PARTS=("$@")
[ ${#PARTS[@]} -eq 0 ] && PARTS=(test base shell stand)
for p in "${PARTS[@]}"; do
  echo "→ $p"
  "$OS" -o "stl/fmm_${p}.stl" -D "part=\"$p\"" "$SCAD" 2>&1 | grep -E "WARNING|ERROR|Total rendering|Volumes" || true
  ls -lh "stl/fmm_${p}.stl" | awk '{print "   " $5 "  " $9}'
done
echo "done: $(pwd)/stl"
