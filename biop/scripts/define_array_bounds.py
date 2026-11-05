"""Script for user to set bounds within which array is printed.

Step 1/4 for printing organoids. Run from BiOP GUI.

Michelle Khoo 09/2025
"""

# -----------------------------------------------
# Prep for array bound definition
# -----------------------------------------------
self.nav.to_home_height(wait=True)

self.gui.show_crosshairs()

self.nav.zc.set_manual_drive(True)

logging.info("Preparing for array bounds definition")

warning = "\n\nNOTE: Manual stage control is temporarily enabled. Drive carefully!"

# -----------------------------------------------
# Calibrate 'corners' of well
# -----------------------------------------------
res = self.pop_popup(
    "Define array bounds",
    "Move pipette to top left corner or click 'No' to end script now." + warning,
    yn=True,
)
if res:
    TL_x = self.nav.zc.get_pos("x")
    TL_y = self.nav.zc.get_pos("y")
else:
    self.nav.zc.set_manual_drive(False)
    raise (DoneScript)

res = self.pop_popup(
    "Define array bounds",
    "Move pipette to top right corner or click 'No' to end script now." + warning,
    yn=True,
)
if res:
    TR_x = self.nav.zc.get_pos("x")
    TR_y = self.nav.zc.get_pos("y")
else:
    self.nav.zc.set_manual_drive(False)
    raise (DoneScript)

res = self.pop_popup(
    "Define array bounds",
    "Move pipette to bottom right corner or click 'No' to end script now." + warning,
    yn=True,
)
if res:
    BR_x = self.nav.zc.get_pos("x")
    BR_y = self.nav.zc.get_pos("y")
else:
    self.nav.zc.set_manual_drive(False)
    raise (DoneScript)

res = self.pop_popup(
    "Define array bounds",
    "Move pipette to bottom left corner or click 'No' to end script now." + warning,
    yn=True,
)
if res:
    BL_x = self.nav.zc.get_pos("x")
    BL_y = self.nav.zc.get_pos("y")
else:
    self.nav.zc.set_manual_drive(False)
    raise (DoneScript)

L_xlim = min(TL_x, BL_x)
R_xlim = max(TR_x, BR_x)
T_ylim = min(TL_y, TR_y)
B_ylim = max(BL_y, BR_y)

# -----------------------------------------------
# Validate bounds
# -----------------------------------------------

if T_ylim < B_ylim:
    self.pop_popup(
        "Invalid array bounds",
        "Top array bound lies below bottom array bound, invalid array bounds were not be saved.",
        err=True,
    )
    raise (DoneScript)

if L_xlim < R_xlim:
    self.pop_popup(
        "Invalid array bounds",
        "Left array bound lies beyond right array bound, invalid array bounds were not be save",
        err=True,
    )
    raise (DoneScript)


# -----------------------------------------------
# Save array bounds
# -----------------------------------------------
self.TL_bound = [L_xlim, T_ylim]
self.BR_bound = [R_xlim, B_ylim]

logging.info("Saved new array bounds for this instance")
