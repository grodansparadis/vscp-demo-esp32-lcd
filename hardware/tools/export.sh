#!/bin/sh
# export.sh - Make the files for manufacturing and the documentation
#
#   hardware/tools/export.sh <kicad-cli>
#
# <kicad-cli> is the kicad-cli of KiCad 10, for example $M/bin/kicad-cli
# with the AppImage mounted (see gen_hardware.py). For each board:
#   hardware/kicad/<board>/<board>.pdf        schematic
#   hardware/kicad/<board>/<board>-bom.csv    bill of materials
#   hardware/kicad/<board>/<board>-erc.rpt    electrical rules check
#   hardware/kicad/<board>/<board>-drc.rpt    design rules check
#   docs/images/<board>-top.png, -bottom.png  pictures of the board
#   docs/images/<board>-schematic.svg         schematic for the docs
# and, once the board is routed (no unconnected items in the DRC report),
#   hardware/kicad/<board>/gerbers/           Gerber and drill files
#   hardware/kicad/<board>/<board>-gerbers.zip  the same, to send to a board maker
#   hardware/kicad/<board>/<board>-pos.csv    part positions, for assembly

set -e
KC=${1:-kicad-cli}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DOCS=$(cd "$ROOT/../docs/images" && pwd)
# 3D models of the parts, for the pictures
: "${KICAD10_3DMODEL_DIR:=$(dirname "$(dirname "$KC")")/usr/share/kicad/3dmodels}"
export KICAD10_3DMODEL_DIR

for size in 1602 2004; do
  b=vscp-lcd-$size
  d=$ROOT/kicad/$b
  "$KC" sch export pdf -o "$d/$b.pdf" "$d/$b.kicad_sch" >/dev/null
  "$KC" sch export svg -o "$DOCS" "$d/$b.kicad_sch" >/dev/null
  mv "$DOCS/$b.svg" "$DOCS/$b-schematic.svg"
  "$KC" sch export bom -o "$d/$b-bom.csv" --group-by Value,Footprint \
    --fields 'Reference,Value,Footprint,${QUANTITY},MPN,Description' \
    --labels 'Refs,Value,Footprint,Qty,MPN,Description' --ref-range-delimiter '' \
    "$d/$b.kicad_sch" >/dev/null
  "$KC" sch erc -o "$d/$b-erc.rpt" "$d/$b.kicad_sch" >/dev/null || true
  "$KC" pcb drc --schematic-parity -o "$d/$b-drc.rpt" "$d/$b.kicad_pcb" >/dev/null || true
  for side in top bottom; do
    "$KC" pcb render --side $side --width 1600 --height 1000 --quality high \
      --background opaque -o "$DOCS/$b-$side.png" "$d/$b.kicad_pcb" >/dev/null
  done
  if grep -q 'Found 0 unconnected pads' "$d/$b-drc.rpt"; then
    rm -rf "$d/gerbers" && mkdir -p "$d/gerbers"
    "$KC" pcb export gerbers -o "$d/gerbers/" \
      --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
      "$d/$b.kicad_pcb" >/dev/null
    "$KC" pcb export drill -o "$d/gerbers/" "$d/$b.kicad_pcb" >/dev/null
    (cd "$d/gerbers" && rm -f "../$b-gerbers.zip" && zip -q "../$b-gerbers.zip" ./*)
    "$KC" pcb export pos --side both --format csv --units mm -o "$d/$b-pos.csv" "$d/$b.kicad_pcb" >/dev/null
    echo "$b: routed, Gerbers in $d/gerbers"
  else
    echo "$b: not routed yet, no Gerbers ($(grep -o 'Found [0-9]* unconnected pads' "$d/$b-drc.rpt"))"
  fi
done
