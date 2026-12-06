"""
import_ses.py - Put the tracks from the Freerouting auto-router on a board

  $K/bin/python3.11 hardware/tools/import_ses.py <board.kicad_pcb> <routes.ses>

Routing a board (gen_hardware.py writes <board>.dsn next to the board):

  freerouting-cli -de vscp-lcd-1602.dsn -do vscp-lcd-1602.ses -mp 100
  import_ses.py vscp-lcd-1602.kicad_pcb vscp-lcd-1602.ses

(freerouting-cli is in the "freerouting-cli-<version>-linux-x64.tar.gz" of
https://github.com/freerouting/freerouting/releases; it has its own Java.)

The tracks and vias are added to the board, the copper zones filled again
and the board saved. Check it with the design rules check afterwards.
"""

import sys

import pcbnew


def main(pcb, ses):
    board = pcbnew.LoadBoard(pcb)
    # SMD pads join the GND pour solidly, through-hole pins by thermal
    # reliefs (easier to solder by hand). With thermal reliefs on the small
    # SMD pads the router's tracks often leave room for only one spoke.
    # (Set before the import: after it the zones' Python objects lose
    # their type in KiCad 10.)
    zones = [board.GetArea(i) for i in range(board.GetAreaCount())]
    for z in zones:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
    # Tracks from an earlier routing go, so the import does not double them
    for t in list(board.GetTracks()):
        board.Remove(t)
    if not pcbnew.ImportSpecctraSES(board, ses):
        sys.exit("Could not import " + ses)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(pcb, board)
    # After the import KiCad 10's Python objects are unusable: count in the file
    text = open(pcb).read()
    tracks, vias = text.count("\n\t(segment"), text.count("\n\t(via")
    print("%s: %d track segments, %d vias" % (pcb, tracks, vias))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
