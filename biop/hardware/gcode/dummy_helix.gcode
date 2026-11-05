; Helix path for testing purposes only (no extrusion)

; SETUP
G21               ; mm units
G17               ; XY plane selection
G90               ; absolute motion

F300              ; set default feedrate

G92 Z0            ; zero height here

; HELIX
G3 Z0.7 I1 J0     ; NOTE Zaber parser has a bug that reads X Y Z coords as abs for helixes (regardless of G90 vs G91)
G3 Z1.4 I1 J0

; FINISH
M30              ; end and home tip