"""Script for printing 3D organoid shapes defined by G-code.

Step 3/4 for printing organoids. Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

NOTE: Navigate to start-of-print position before running the script.
Development in-progress, may contain minor bugs.

Michelle Khoo 09/2025
"""

from pathlib import Path

from biop.hardware.gcode_executor import GCodeExec


# -----------------------------------------------
# Verify ready to run G-code
# -----------------------------------------------

gcode_folder = Path(__file__).parent.parent / "hardware" / "gcode"

res = self.pop_popup(
    "Run G-code?",
    (
        "Is slurry loaded and tip/plate in desired start-of-print position?"
        f"\n\nClick 'Yes' to run {consts.gcode_file} or 'No' cancel."
    ),
    yn=True,
)

if not res:
    raise (DoneScript)

# -----------------------------------------------
# Prepare Zaber stages to run G-code
# -----------------------------------------------

# Disable manual drive
cached_manual = self.nav.zc.check_manual_drive()
self.nav.zc.set_manual_drive(False)

# Save desired print start point
cached_x = self.nav.zc.get_pos("x")
cached_y = self.nav.zc.get_pos("y")
cached_h = self.nav.zc.get_pos("h")

# Move tip to safe position
self.nav.zc.home_all(wait=True)

# Navigate to hardware home
# Zaber requires that each stage homes to limit switch before starting G-code stream
self.nav.zc.move_arm("x", dist=0.0, wait=True)  # Optional: Configured home is hw home
# Required: Configured 'y' and 'h' home doesn't hit limit switch!
self.nav.zc.move_arm("y", dist=0.0, wait=True)
self.nav.zc.move_arm("h", dist=0.0, wait=True)
sleep(1)  # Ensure home is registered before starting stream

# Return to desired print pos
self.nav.zc.move_arm("h", wait=True)
self.nav.zc.move_arm("x", cached_x, wait=True)
self.nav.zc.move_arm("y", cached_y, wait=True)
self.nav.zc.move_arm("h", cached_h, wait=True)

# -----------------------------------------------
# Run G-code
# -----------------------------------------------

gce = GCodeExec(self.nav.zc, self.piezo)
for line in gce.run_gcode(gcode_folder / consts.gcode_file):
    self.break_check()

# -----------------------------------------------
# Restore hardware
# -----------------------------------------------

self.nav.zc.set_manual_drive(cached_manual)
