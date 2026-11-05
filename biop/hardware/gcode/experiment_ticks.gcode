; Vertical tube with protruding ticks to simulate crypts on intestinal tubes

; SETUP
G21            ; mm units
G91            ; relative motion

F50            ; set default feedrate

G92 X0 Y0 Z0   ; zero all axes here. NOTE this is necessary for successful utilization of G1

; major axis and ticks
G1 Z0.5 E0.5
G1 X0.7
G1 X-0.7 E0.7

G1 Z0.5 E0.5
G1 Y0.7
G1 Y-0.7 E0.7

G1 Z0.5 E0.5
G1 X-0.7
G1 X0.7 E0.7

G1 Z0.5 E0.5
G1 Y-0.7
G1 Y0.7 E0.7

G1 Z0.5 E0.5

; FINISH
G92 X0 Y0      ; zero X and Y axes
M30            ; end