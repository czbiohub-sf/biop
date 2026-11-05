"""Script for loading slurry before printing array.

Step 2/4 for printing organoids. Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

Michelle Khoo 09/2025
"""

import biop.scripts.helpers.functions as helpers

importlib.reload(helpers)  # Make sure mid-run edits to helpers are loaded


# -----------------------------------------------
# Check desired constants
# -----------------------------------------------
if consts.init_piezo_draw_pos < consts.final_piezo_draw_pos:
    self.pop_popup(
        "Invalid piezo draw",
        "Final piezo draw position is larger than initial draw position",
        err=True,
    )
    raise (DoneScript)

# Check wells exist in current inkplate
helpers.ink_well_exists(self, consts.slurry_well, "slurry well")

# -----------------------------------------------
# Get current piezo position
# -----------------------------------------------
current_pos = self.piezo.get_set_pos()
if current_pos - consts.init_piezo_draw_pos > 0.001:  # allows for rounding err
    res = self.pop_popup(
        "Incorrect initial piezo position",
        (
            f"Current piezo position ({current_pos:.2f} um) is greater than "
            f"initial slurry loading position ({consts.init_piezo_draw_pos:.2f} um). "
            "Load slurry anyways?"
        ),
        yn=True,
    )

    if not res:
        raise (DoneScript)

# -----------------------------------------------
# Prepare to load slurry
# -----------------------------------------------
self.piezo.set_velocity(consts.piezo_draw_speed)

self.vc.set_idle()

logging.info("Preparing to load slurry")

self.nav.to_home_height(wait=True)
self.nav.to_ink_well(consts.slurry_well, wait=True)
self.piezo.to_pos_and_validate(consts.init_piezo_draw_pos)
sleep(1)

self.break_check()

# -----------------------------------------------
# Load slurry
# -----------------------------------------------
self.nav.to_ink_height(wait=True)
if consts.fluidize_load:
    helpers.fluidize(self, consts, self.piezo.get_pos(), flip=True)
self.piezo.to_pos_and_validate(consts.final_piezo_draw_pos)

logging.info("Loaded slurry and starting draw time buffer")
sleep(consts.mid_load_pause)
logging.info("Loaded slurry and ending draw time buffer")

self.nav.to_home_height(wait=True)

self.break_check()

# -----------------------------------------------
# Prime tip
# -----------------------------------------------
logging.info("Loaded slurry and priming tip")

self.piezo.to_pos_and_validate(consts.fluidizing_piezo_load_pos)
sleep(consts.post_load_pauses)

self.nav.to_ink_height(wait=True)
sleep(consts.post_load_pauses)

self.nav.to_home_height(wait=True)

logging.info("Done loading slurry")
